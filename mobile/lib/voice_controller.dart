import 'dart:async';
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';
import 'app_state.dart';
import 'services/device.dart';
import 'services/live_voice.dart';

class PendingAction {
  final String id;
  final String summary;
  PendingAction(this.id, this.summary);
}

/// One conversation. A live speech-to-speech session is used when the server offers it;
/// otherwise: listen → ask the server → act → speak → listen again.
class VoiceController extends ChangeNotifier {
  final AppState app;
  VoiceController(this.app) {
    _tts.awaitSpeakCompletion(true);
    _tts.setSpeechRate(0.5);
  }

  bool listening = false;
  bool thinking = false;
  bool speaking = false;
  bool autoListen = true;
  bool active = false; // the voice sheet is open
  String transcript = '';
  String reply = '';
  List<PendingAction> pending = [];
  List<Map<String, dynamic>> links = [];

  final _stt = SpeechToText();
  final _tts = FlutterTts();
  final _player = AudioPlayer();
  bool _sttReady = false;
  bool _submitted = true;
  String? _conversationId;
  int _speech = 0; // bumps whenever speech is interrupted

  LiveSession? _live;
  bool connecting = false;
  int _attempt = 0; // bumps whenever a live session is opened or abandoned
  String? _queued; // typed or tapped while the live session was still connecting
  DateTime? _turnEndedAt; // null while a turn is in progress
  bool _newTurn = false;

  bool get isLive => _live != null;

  Future<void> open() async {
    active = true;
    transcript = '';
    reply = '';
    links = [];
    _queued = null;
    notifyListeners();
    await startConversation();
  }

  /// Opens a live session, falling back to the phone's own speech recognition.
  Future<void> startConversation() async {
    final api = app.api;
    if (api == null || connecting || _live != null) return;
    await _stt.cancel();
    await _stopSpeaking();
    _submitted = true;
    listening = false;
    thinking = false;
    connecting = true;
    reply = '';
    transcript = '';
    notifyListeners();

    final attempt = ++_attempt;
    late final LiveSession session;
    session = LiveSession(audio: DeviceLiveAudio(), onEvent: (event) {
      if (attempt == _attempt) _onLive(session, event);
    });
    _pendingLive = session;
    try {
      await session.start(api.liveUrl(conversationId: _conversationId));
    } on LiveUnavailable {
      if (attempt != _attempt) return;
      _pendingLive = null;
      connecting = false;
      final queued = _queued;
      _queued = null;
      notifyListeners();
      if (!active) return;
      queued != null ? await _sendTurn(queued) : await startListening();
      return;
    }
    if (attempt != _attempt || !active) {
      await session.close();
      return;
    }
    _pendingLive = null;
    _live = session;
    connecting = false;
    listening = true;
    _newTurn = false;
    HapticFeedback.mediumImpact();
    final queued = _queued;
    _queued = null;
    if (queued != null) _sendLive(queued);
    notifyListeners();
  }

  LiveSession? _pendingLive;

  Future<void> _endLive() async {
    _attempt++;
    final sessions = [_live, _pendingLive];
    if (_live != null || connecting) {
      listening = false;
      thinking = false;
      speaking = false;
      connecting = false;
    }
    _live = null;
    _pendingLive = null;
    for (final s in sessions) {
      await s?.close();
    }
  }

  /// The app went to the background: nothing may keep listening.
  Future<void> pause() async {
    await _endLive();
    _submitted = true;
    listening = false;
    await _stt.cancel();
    notifyListeners();
  }

  void _sendLive(String text) {
    transcript = text;
    reply = '';
    links = [];
    thinking = true;
    listening = false;
    _newTurn = false;
    _turnEndedAt = null;
    _live!.sendText(text);
  }

  void _onLive(LiveSession session, Map<String, dynamic> event) {
    switch (event['type']) {
      case 'ready':
        _conversationId = event['conversation_id']?.toString() ?? _conversationId;
      case 'transcript':
        // The last words of what the user said can arrive just after the turn ends.
        final late = _turnEndedAt != null &&
            DateTime.now().difference(_turnEndedAt!) < const Duration(milliseconds: 1500);
        if (_newTurn && !(late && event['role'] == 'user')) {
          transcript = '';
          reply = '';
          links = [];
          _newTurn = false;
          _turnEndedAt = null;
        }
        if (event['role'] == 'user') {
          transcript += event['text'].toString();
        } else {
          reply += event['text'].toString();
          thinking = false;
        }
      case 'state':
        thinking = true;
        listening = false;
      case 'action':
        links = [...links, ..._urlActions(event['client_actions'])];
        unawaited(app.refresh());
      case 'pending':
        pending = _pendingFrom(event['pending']);
      case 'speaking':
        speaking = event['value'] == true;
        if (speaking) thinking = false;
        listening = !speaking && !thinking;
      case 'turn_complete':
        _newTurn = true;
        _turnEndedAt = DateTime.now();
      case 'turn_done':
        thinking = false;
        listening = true;
        if (links.isNotEmpty) unawaited(openLink(links.first['url'].toString()));
      case 'closed':
        _live = null;
        listening = false;
        thinking = false;
        speaking = false;
        if (event['error'] != null) reply = event['error'].toString();
    }
    notifyListeners();
  }

  List<Map<String, dynamic>> _urlActions(Object? clientActions) => [
    for (final a in (clientActions as List? ?? []))
      if (a is Map && a['type'] == 'open_url') Map<String, dynamic>.from(a),
  ];

  List<PendingAction> _pendingFrom(Object? list) => [
    for (final p in (list as List? ?? []))
      PendingAction(p['operation_id'].toString(), p['summary'].toString()),
  ];

  Future<void> close() async {
    active = false;
    _queued = null;
    await _endLive();
    _submitted = true;
    listening = false;
    await _stt.cancel();
    await _stopSpeaking();
    notifyListeners();
  }

  /// The big orb: stops a reply, switches the microphone off, or starts talking again.
  Future<void> toggleMic() async {
    final live = _live;
    if (live != null) {
      if (live.speaking) {
        await live.interrupt();
      } else {
        await _endLive();
      }
      notifyListeners();
    } else if (connecting) {
      return;
    } else if (listening) {
      await _finishListening();
    } else {
      await startConversation();
    }
  }

  void setAutoListen(bool value) {
    autoListen = value;
    notifyListeners();
  }

  Future<void> startListening() async {
    if (listening || thinking) return;
    await _stopSpeaking();
    if (!_sttReady) {
      _sttReady = await _stt.initialize(
        onError: (e) {
          listening = false;
          // Silence just ends the turn; anything else is worth telling the user.
          if (!e.errorMsg.contains('no_match') && !e.errorMsg.contains('timeout')) {
            reply = 'Mic error: ${e.errorMsg}';
          }
          notifyListeners();
        },
        onStatus: (s) {
          if (s == 'done') _finishListening();
        },
      );
    }
    if (!_sttReady) {
      reply = 'Mic chalu nahi hua. Phone Settings me Drishti ko Microphone permission do, aur Google app/voice input on rakho.';
      notifyListeners();
      return;
    }
    if (!active) return;
    HapticFeedback.mediumImpact();
    _submitted = false;
    listening = true;
    transcript = '';
    notifyListeners();

    final locale = {'hi': 'hi_IN', 'mr': 'mr_IN', 'gu': 'gu_IN'}[app.language] ?? 'en_IN';
    await _stt.listen(
      localeId: locale,
      listenFor: const Duration(seconds: 30),
      pauseFor: const Duration(seconds: 4),
      onResult: (r) {
        if (_submitted) return;
        transcript = r.recognizedWords;
        notifyListeners();
        if (r.finalResult) _finishListening();
      },
    );
  }

  Future<void> _finishListening() async {
    if (_submitted) return;
    _submitted = true;
    listening = false;
    notifyListeners();
    await _stt.stop();
    if (transcript.trim().isNotEmpty) await _sendTurn(transcript);
  }

  /// A typed or tapped request. It goes through the live session, opening one if needed.
  Future<void> send(String text) async {
    if (text.trim().isEmpty) return;
    if (_live != null) {
      _sendLive(text.trim());
      notifyListeners();
    } else if (connecting) {
      _queued = text.trim();
    } else {
      _queued = text.trim();
      await startConversation();
    }
  }

  /// One request and reply over HTTP, used when live voice is unavailable.
  Future<void> _sendTurn(String text) async {
    final api = app.api;
    if (api == null || thinking || text.trim().isEmpty) return;
    _submitted = true;
    listening = false;
    await _stt.cancel();
    await _stopSpeaking();
    transcript = text.trim();
    reply = '';
    links = [];
    thinking = true;
    notifyListeners();
    try {
      final r = await api.sendTurn(transcript, conversationId: _conversationId);
      _conversationId = r['conversation_id']?.toString() ?? _conversationId;
      reply = (r['text'] ?? '').toString();
      final error = r['error']?.toString();
      if (reply.isEmpty) reply = error ?? 'Koi jawab nahi mila.';
      pending = _pendingFrom(r['pending']);
      thinking = false;
      notifyListeners();
      unawaited(app.refresh());
      await _respond(r['client_actions'], (r['language'] ?? app.language).toString(),
          listenAgain: error == null);
    } catch (_) {
      thinking = false;
      reply = 'Server se connect nahi ho paya. Backend aur URL check karo.';
      notifyListeners();
    }
  }

  Future<void> confirm(PendingAction action) async {
    pending = pending.where((p) => p.id != action.id).toList();
    thinking = true;
    notifyListeners();
    try {
      final r = await app.api!.confirm(action.id);
      reply = (r['error'] ?? r['summary'] ?? '').toString();
      thinking = false;
      notifyListeners();
      unawaited(app.refresh());
      await _respond(r['client_actions'], 'en', listenAgain: false, speakIt: false);
    } catch (_) {
      thinking = false;
      reply = 'Confirm nahi ho paya.';
      notifyListeners();
    }
  }

  Future<void> reject(PendingAction action) async {
    pending = pending.where((p) => p.id != action.id).toList();
    reply = 'Theek hai, cancel kar diya.';
    notifyListeners();
    try { await app.api!.cancel(action.id); } catch (_) {}
  }

  Future<void> openLink(String url) async {
    await _endLive(); // the microphone is released before another app opens
    await _stopSpeaking();
    notifyListeners();
    if (!await Device.openUrl(url)) {
      reply = 'Yeh kholne ke liye phone me koi app nahi mila.';
      notifyListeners();
    }
  }

  Future<void> _respond(Object? clientActions, String language,
      {required bool listenAgain, bool speakIt = true}) async {
    links = _urlActions(clientActions);
    notifyListeners();
    final turn = _speech;
    if (speakIt && active) await _speak(reply, language);
    if (!active || turn != _speech) return;
    if (links.isNotEmpty) {
      await openLink(links.first['url'].toString());
    } else if (listenAgain && autoListen) {
      await startListening();
    }
  }

  Future<void> _speak(String text, String language) async {
    final turn = _speech;
    speaking = true;
    notifyListeners();
    try {
      final finished = _player.onPlayerComplete.first;
      await _player.play(UrlSource(app.api!.ttsUrl(text, language), mimeType: 'audio/mpeg'));
      await Future.any([finished, _interrupted(turn)]).timeout(const Duration(seconds: 90));
    } catch (_) {
      if (turn == _speech) {
        await _tts.setLanguage('$language-IN');
        await _tts.speak(text);
      }
    }
    speaking = false;
    notifyListeners();
  }

  Future<void> _interrupted(int turn) async {
    while (turn == _speech) {
      await Future.delayed(const Duration(milliseconds: 150));
    }
  }

  Future<void> _stopSpeaking() async {
    if (!speaking) return;
    _speech++;
    speaking = false;
    await _player.stop();
    await _tts.stop();
  }
}

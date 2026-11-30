import 'dart:async';
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';
import 'app_state.dart';
import 'services/device.dart';

class PendingAction {
  final String id;
  final String summary;
  PendingAction(this.id, this.summary);
}

/// One conversation: listen → ask the server → act → speak → listen again.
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

  Future<void> open() async {
    active = true;
    transcript = '';
    reply = '';
    links = [];
    notifyListeners();
    await startListening();
  }

  Future<void> close() async {
    active = false;
    _submitted = true;
    listening = false;
    await _stt.cancel();
    await _stopSpeaking();
    notifyListeners();
  }

  Future<void> toggleMic() => listening ? _finishListening() : startListening();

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
    if (transcript.trim().isNotEmpty) await send(transcript);
  }

  Future<void> send(String text) async {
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
      pending = [
        for (final p in (r['pending'] as List? ?? []))
          PendingAction(p['operation_id'].toString(), p['summary'].toString()),
      ];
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
    await _stopSpeaking();
    if (!await Device.openUrl(url)) {
      reply = 'Yeh kholne ke liye phone me koi app nahi mila.';
      notifyListeners();
    }
  }

  Future<void> _respond(Object? clientActions, String language,
      {required bool listenAgain, bool speakIt = true}) async {
    links = [
      for (final a in (clientActions as List? ?? []))
        if (a is Map && a['type'] == 'open_url') Map<String, dynamic>.from(a),
    ];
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

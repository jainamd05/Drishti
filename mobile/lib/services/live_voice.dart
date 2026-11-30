import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_pcm_sound/flutter_pcm_sound.dart';
import 'package:record/record.dart';

/// Microphone in, reply audio out. Separate from [LiveSession] so tests can replace it.
abstract class LiveAudio {
  /// 16 kHz mono PCM16 from the microphone, or null when permission is refused.
  Future<Stream<Uint8List>?> startMic();

  /// Queue 24 kHz mono PCM16 for playback.
  Future<void> play(Uint8List pcm);

  /// Drop everything still queued.
  Future<void> flush();

  Future<void> dispose();
}

class DeviceLiveAudio implements LiveAudio {
  final _recorder = AudioRecorder();
  Future<void> _playback = Future.value(); // player calls must run one after another
  bool _playerReady = false;

  @override
  Future<Stream<Uint8List>?> startMic() async {
    if (!await _recorder.hasPermission()) return null;
    return _recorder.startStream(const RecordConfig(
      encoder: AudioEncoder.pcm16bits,
      sampleRate: 16000,
      numChannels: 1,
      echoCancel: true,
      noiseSuppress: true,
      // Our own playback must not pause the microphone.
      audioInterruption: AudioInterruptionMode.none,
    ));
  }

  Future<void> _queue(Future<void> Function() step) => _playback = _playback.then((_) => step()).catchError((_) {});

  @override
  Future<void> play(Uint8List pcm) => _queue(() async {
    if (!_playerReady) {
      await FlutterPcmSound.setLogLevel(LogLevel.none);
      await FlutterPcmSound.setup(sampleRate: 24000, channelCount: 1);
      _playerReady = true;
    }
    final copy = Uint8List.fromList(pcm);
    await FlutterPcmSound.feed(PcmArrayInt16(bytes: ByteData.sublistView(copy)));
  });

  @override
  Future<void> flush() => _queue(() async {
    if (!_playerReady) return;
    _playerReady = false;
    await FlutterPcmSound.release();
  });

  @override
  Future<void> dispose() async {
    await flush();
    await _recorder.dispose();
  }
}

class LiveUnavailable implements Exception {
  final String message;
  LiveUnavailable(this.message);
  @override
  String toString() => message;
}

/// One open conversation with the server's /live endpoint.
///
/// Every server message reaches [onEvent] unchanged. Three events are added here:
/// `speaking` (value), `turn_done` (the reply has finished playing) and `closed` (error).
///
/// The microphone is held back while a reply plays, so the phone's speaker can never be
/// heard as the user talking. [interrupt] stops the reply early.
class LiveSession {
  final LiveAudio audio;
  final void Function(Map<String, dynamic> event) onEvent;
  LiveSession({required this.audio, required this.onEvent});

  static const _tail = Duration(milliseconds: 300); // speaker echo that outlasts the audio

  WebSocket? _socket;
  StreamSubscription<Uint8List>? _mic;
  Timer? _playTimer, _pingTimer;
  DateTime _playUntil = DateTime.fromMillisecondsSinceEpoch(0);
  bool _speaking = false, _turnEnded = false, _discard = false, _closed = false;
  final _ready = Completer<void>();

  bool get speaking => _speaking;

  /// Connects and starts the microphone. Throws [LiveUnavailable] if that is not possible.
  Future<void> start(Uri url) async {
    try {
      final connecting = WebSocket.connect(url.toString());
      _socket = await connecting.timeout(const Duration(seconds: 10), onTimeout: () {
        connecting.then((late) => late.close(), onError: (_) {});
        throw TimeoutException('connect');
      });
      if (_closed) throw LiveUnavailable('Closed');
      _socket!.listen(_receive, onDone: () => _end(null), onError: (_) => _end('Connection lost.'));
      await _ready.future.timeout(const Duration(seconds: 15));
      final stream = await audio.startMic();
      if (stream == null) throw LiveUnavailable('Microphone permission is needed.');
      if (_closed) throw LiveUnavailable('Closed');
      _mic = stream.listen((frame) {
        if (!_speaking) _add(frame);
      });
      _pingTimer = Timer.periodic(const Duration(seconds: 20), (_) => _sendJson({'type': 'ping'}));
    } catch (e) {
      await close();
      unawaited(_socket?.close().catchError((_) {}) ?? Future.value()); // it may have connected after close()
      throw e is LiveUnavailable ? e : LiveUnavailable('Live voice is not reachable.');
    }
  }

  void sendText(String text) {
    _discard = false;
    interrupt(discardRest: false);
    _sendJson({'type': 'text', 'text': text});
  }

  /// Stops the reply that is playing. With [discardRest], audio still arriving for it is ignored.
  Future<void> interrupt({bool discardRest = true}) async {
    if (discardRest && !_turnEnded) _discard = true;
    if (!_speaking) return;
    _playTimer?.cancel();
    _playUntil = DateTime.now();
    await audio.flush();
    _finishPlaying();
  }

  Future<void> close() async {
    if (_closed) return;
    _closed = true;
    _playTimer?.cancel();
    _pingTimer?.cancel();
    await _mic?.cancel();
    // Closing waits for the server's reply, which must not hold up the microphone release.
    unawaited(_socket?.close().catchError((_) {}) ?? Future.value());
    await audio.dispose();
  }

  void _add(Object data) {
    if (!_closed && _socket?.readyState == WebSocket.open) _socket!.add(data);
  }

  void _sendJson(Map<String, dynamic> msg) => _add(jsonEncode(msg));

  void _receive(dynamic data) {
    if (_closed) return;
    if (data is List<int>) {
      if (!_discard) _play(data is Uint8List ? data : Uint8List.fromList(data));
      return;
    }
    final Map<String, dynamic> event;
    try {
      event = Map<String, dynamic>.from(jsonDecode(data as String) as Map);
    } catch (_) {
      return;
    }
    switch (event['type']) {
      case 'ready':
        if (!_ready.isCompleted) _ready.complete();
        onEvent(event);
      case 'error':
        _end((event['error'] ?? 'Live voice stopped.').toString());
      case 'ended':
        _end(null);
      case 'interrupted':
        interrupt(discardRest: false);
        onEvent(event);
      case 'turn_complete':
        _discard = false;
        _turnEnded = true;
        onEvent(event);
        if (!_speaking) _turnDone();
      default:
        onEvent(event);
    }
  }

  void _play(Uint8List pcm) {
    _turnEnded = false;
    audio.play(pcm);
    final now = DateTime.now();
    // 24 000 samples a second, two bytes each.
    final length = Duration(microseconds: pcm.length * 1000000 ~/ 48000);
    _playUntil = (_playUntil.isAfter(now) ? _playUntil : now).add(length);
    _playTimer?.cancel();
    _playTimer = Timer(_playUntil.difference(now) + _tail, _finishPlaying);
    if (!_speaking) {
      _speaking = true;
      onEvent({'type': 'speaking', 'value': true});
    }
  }

  void _finishPlaying() {
    if (_closed || !_speaking) return;
    _speaking = false;
    onEvent({'type': 'speaking', 'value': false});
    if (_turnEnded) _turnDone();
  }

  void _turnDone() => onEvent({'type': 'turn_done'});

  /// The server or the network ended the conversation.
  void _end(String? error) {
    if (_closed) return;
    if (!_ready.isCompleted) {
      _ready.completeError(LiveUnavailable(error ?? 'Live voice is not available.'));
      return;
    }
    close();
    onEvent({'type': 'closed', 'error': error});
  }
}

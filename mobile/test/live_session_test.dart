import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/api_service.dart';
import 'package:mobile/services/live_voice.dart';

class FakeAudio implements LiveAudio {
  final mic = StreamController<Uint8List>();
  final played = <int>[];
  bool allowed = true, flushed = false, disposed = false;

  @override
  Future<Stream<Uint8List>?> startMic() async => allowed ? mic.stream : null;
  @override
  Future<void> play(Uint8List pcm) async => played.addAll(pcm);
  @override
  Future<void> flush() async => flushed = true;
  @override
  Future<void> dispose() async => disposed = true;
}

Future<void> pause([int ms = 80]) => Future.delayed(Duration(milliseconds: ms));

void main() {
  late HttpServer server;
  late FakeAudio audio;
  late List<Map<String, dynamic>> events;
  late List<dynamic> received;
  WebSocket? serverSocket;
  var greeting = <String, dynamic>{'type': 'ready', 'conversation_id': 'c1'};

  setUp(() async {
    greeting = {'type': 'ready', 'conversation_id': 'c1'};
    audio = FakeAudio();
    events = [];
    received = [];
    server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    server.listen((request) async {
      final socket = await WebSocketTransformer.upgrade(request);
      serverSocket = socket;
      socket.listen(received.add);
      socket.add(jsonEncode(greeting));
    });
  });
  tearDown(() => server.close(force: true));

  Uri url() => ApiService(baseUrl: 'http://127.0.0.1:${server.port}/', accessKey: 'app-key').liveUrl();
  LiveSession session() => LiveSession(audio: audio, onEvent: events.add);
  List<String> types() => [for (final e in events) e['type'] as String];

  test('builds a secure address from an https server', () {
    final uri = ApiService(baseUrl: 'https://example.org', accessKey: 'k').liveUrl(conversationId: 'c');
    expect(uri.toString(), 'wss://example.org/live?key=k&conversation_id=c');
  });

  test('holds the microphone back while a reply plays', () async {
    final live = session();
    await live.start(url());
    audio.mic.add(Uint8List.fromList([1, 1]));
    await pause();
    expect(received.whereType<List<int>>(), hasLength(1));

    serverSocket!.add(Uint8List(4800)); // 100 ms of reply
    serverSocket!.add(jsonEncode({'type': 'turn_complete'}));
    await pause(30);
    expect(live.speaking, isTrue);
    audio.mic.add(Uint8List.fromList([2, 2]));
    await pause(30);
    expect(received.whereType<List<int>>(), hasLength(1));
    expect(types(), isNot(contains('turn_done')));

    await pause(600);
    expect(live.speaking, isFalse);
    expect(types().last, 'turn_done');
    audio.mic.add(Uint8List.fromList([3, 3]));
    await pause();
    expect(received.whereType<List<int>>(), hasLength(2));
    expect(audio.played, hasLength(4800));
    await live.close();
    expect(audio.disposed, isTrue);
  });

  test('interrupting drops the rest of that reply only', () async {
    final live = session();
    await live.start(url());
    serverSocket!.add(Uint8List(48000));
    await pause();
    await live.interrupt();
    expect(audio.flushed, isTrue);
    expect(live.speaking, isFalse);
    serverSocket!.add(Uint8List(480));
    serverSocket!.add(jsonEncode({'type': 'turn_complete'}));
    serverSocket!.add(Uint8List(240));
    await pause();
    expect(audio.played, hasLength(48240));
    await live.close();
  });

  test('a server that refuses is reported as unavailable', () async {
    greeting = {'type': 'error', 'error': 'No key'};
    await expectLater(session().start(url()), throwsA(isA<LiveUnavailable>()));
    expect(audio.disposed, isTrue);
  });

  test('a refused microphone is reported as unavailable', () async {
    audio.allowed = false;
    await expectLater(session().start(url()), throwsA(isA<LiveUnavailable>()));
  });

  test('the server ending the conversation closes the session', () async {
    await session().start(url());
    serverSocket!.add(jsonEncode({'type': 'ended', 'reason': 'idle'}));
    await pause();
    expect(types().last, 'closed');
    expect(audio.disposed, isTrue);
  });
}

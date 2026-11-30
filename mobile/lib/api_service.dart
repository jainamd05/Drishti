import 'dart:convert';
import 'package:http/http.dart' as http;
import 'models.dart';

class ApiService {
  final String baseUrl;
  final String accessKey;

  ApiService({required String baseUrl, required this.accessKey})
      : baseUrl = baseUrl.trim().replaceAll(RegExp(r'/+$'), '');

  Map<String, String> get _headers => {
    if (accessKey.isNotEmpty) 'x-drishti-token': accessKey,
    'Content-Type': 'application/json',
  };

  Future<Map<String, dynamic>> _post(String path, Map<String, dynamic> body) async {
    final res = await http
        .post(Uri.parse('$baseUrl$path'), headers: _headers, body: jsonEncode(body))
        .timeout(const Duration(seconds: 45));
    if (res.statusCode != 200) throw Exception('Server error ${res.statusCode}');
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  Future<AppData> loadState() async {
    final res = await http
        .get(Uri.parse('$baseUrl/api/state'), headers: _headers)
        .timeout(const Duration(seconds: 15));
    if (res.statusCode != 200) throw Exception('Server error ${res.statusCode}');
    final json = jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
    return AppData.fromJson(json['data'] as Map<String, dynamic>);
  }

  /// Returns the final "reply" event of one voice turn.
  Future<Map<String, dynamic>> sendTurn(String text, {String? conversationId}) async {
    final data = await _post('/api/agent/turn', {
      'text': text,
      if (conversationId != null) 'conversation_id': conversationId,
    });
    return Map<String, dynamic>.from(data['reply'] as Map);
  }

  /// Tells the server the user's name, language and comfort choices from onboarding.
  Future<void> onboard({required String name, required String language, required bool largerText}) =>
      _post('/api/onboarding', {'name': name, 'language': language, 'larger_text': largerText});

  Future<Map<String, dynamic>> confirm(String operationId) => _post('/api/actions/$operationId/confirm', {});

  Future<void> cancel(String operationId) => _post('/api/actions/$operationId/cancel', {});

  /// WebSocket address of a live speech-to-speech conversation.
  Uri liveUrl({String? conversationId}) {
    final base = Uri.parse(baseUrl);
    final query = {
      if (accessKey.isNotEmpty) 'key': accessKey,
      if (conversationId != null) 'conversation_id': conversationId,
    };
    return base.replace(
      scheme: base.scheme == 'https' ? 'wss' : 'ws',
      path: '${base.path}/live',
      queryParameters: query.isEmpty ? null : query,
    );
  }

  String ttsUrl(String text, String language) => Uri.parse('$baseUrl/api/tts').replace(queryParameters: {
    'text': text,
    'lang': language,
    if (accessKey.isNotEmpty) 'key': accessKey,
  }).toString();
}

import 'dart:convert';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'models.dart';
import 'api_service.dart';
import 'services/alarms.dart';
import 'services/device.dart';

/// Server used when none has been entered. Override at build time with
/// --dart-define=DRISHTI_SERVER=https://... ; an empty value brings back the Setup screen.
const defaultServerUrl = String.fromEnvironment('DRISHTI_SERVER', defaultValue: 'https://drishti-app.duckdns.org');

/// A long random key, generated once per install. A multi-device server uses it as this phone's
/// private device ID, so every phone gets its own data without signing in.
String _newDeviceKey() {
  final rnd = Random.secure();
  final bytes = List<int>.generate(24, (_) => rnd.nextInt(256));
  return 'app-${base64Url.encode(bytes).replaceAll('=', '')}';
}

/// Turns network exceptions into something a non-technical user can act on.
String _friendlyError(Object e) {
  final s = e.toString();
  if (s.contains('Failed host lookup') || s.contains('No address associated')) {
    return 'The server address could not be found. Check your internet, or tap "Use Drishti server".';
  }
  if (s.contains('SocketException') || s.contains('Connection refused') || s.contains('Connection reset') ||
      s.contains('HandshakeException') || s.contains('TimeoutException')) {
    return 'The server is not responding. Check your internet and try again.';
  }
  if (s.contains('Server error 401')) return 'This phone was not accepted by the server. Tap "Use Drishti server".';
  if (s.contains('Server error 503')) return 'The server is busy. Please try again in a little while.';
  return s;
}

class AppState extends ChangeNotifier {
  String serverUrl = '';
  String accessKey = '';
  /// True only when someone typed a different server in Settings. Otherwise the app always
  /// follows the server built into this APK, so installing a newer APK moves it to the new server
  /// instead of keeping an old saved address (e.g. an expired trycloudflare tunnel).
  bool serverCustom = false;
  String userName = '';
  String language = 'en';
  bool bigText = false;
  bool onboardingDone = false;
  bool systemBubble = false;

  AppData data = AppData.empty();
  ApiService? _api;
  bool isLoading = false;
  String? error;

  ApiService? get api => _api;

  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    serverUrl = prefs.getString('serverUrl') ?? '';
    accessKey = prefs.getString('accessKey') ?? '';
    serverCustom = prefs.getBool('serverCustom') ?? false;
    if (!serverCustom && defaultServerUrl.isNotEmpty && serverUrl != defaultServerUrl) {
      serverUrl = defaultServerUrl;
      await prefs.setString('serverUrl', serverUrl);
      // A key from an older build may be a shared password typed by hand; on the built-in
      // server every phone needs its own private device key.
      if (!accessKey.startsWith('app-')) accessKey = '';
    }
    if (accessKey.isEmpty) {
      accessKey = _newDeviceKey();
      await prefs.setString('accessKey', accessKey);
    }
    userName = prefs.getString('userName') ?? '';
    language = prefs.getString('language') ?? 'en';
    bigText = prefs.getBool('bigText') ?? false;
    onboardingDone = prefs.getBool('onboardingDone') ?? false;

    systemBubble = prefs.getBool('systemBubble') ?? false;

    // The access key is optional, and startup must not wait for the network.
    if (serverUrl.isNotEmpty) _connect();
    notifyListeners();
  }

  Future<void> saveSettings({
    String? url,
    String? key,
    String? name,
    String? lang,
    bool? big,
    bool? done,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    if (url != null) { serverUrl = url; prefs.setString('serverUrl', url); }
    if (key != null) { accessKey = key; prefs.setString('accessKey', key); }
    if (name != null) { userName = name; prefs.setString('userName', name); }
    if (lang != null) { language = lang; prefs.setString('language', lang); }
    if (big != null) { bigText = big; prefs.setBool('bigText', big); }
    if (done != null) { onboardingDone = done; prefs.setBool('onboardingDone', done); }
    notifyListeners();
  }

  Future<void> connect(String url, String key) async {
    serverUrl = url;
    accessKey = key.isEmpty ? _newDeviceKey() : key;
    serverCustom = url.replaceAll(RegExp(r'/+$'), '') != defaultServerUrl;
    final prefs = await SharedPreferences.getInstance();
    prefs.setString('serverUrl', serverUrl);
    prefs.setString('accessKey', accessKey);
    prefs.setBool('serverCustom', serverCustom);
    await _connect();
  }

  bool get usingDefaultServer => defaultServerUrl.isNotEmpty && serverUrl == defaultServerUrl;

  /// Go back to the server built into this APK, with this phone's own private key.
  Future<void> useDefaultServer() async {
    final key = accessKey.startsWith('app-') ? accessKey : _newDeviceKey();
    await connect(defaultServerUrl, key);
  }

  Future<void> _connect() async {
    _api = ApiService(baseUrl: serverUrl, accessKey: accessKey);
    await refresh();
  }

  Future<void> refresh() async {
    if (_api == null) return;
    isLoading = true;
    error = null;
    notifyListeners();
    try {
      data = await _api!.loadState();
      await Alarms.sync(data.reminders);
    } catch (e) {
      error = _friendlyError(e);
    }
    isLoading = false;
    notifyListeners();
  }

  /// Returns false when the user still has to grant "display over other apps".
  Future<bool> setSystemBubble(bool on) async {
    if (on && !await Device.canOverlay()) {
      await Device.requestOverlay();
      return false;
    }
    on ? await Device.startBubble() : await Device.stopBubble();
    systemBubble = on;
    (await SharedPreferences.getInstance()).setBool('systemBubble', on);
    notifyListeners();
    return true;
  }
}

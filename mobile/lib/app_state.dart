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
const defaultServerUrl = String.fromEnvironment('DRISHTI_SERVER', defaultValue: 'https://drishti-voice.fly.dev');

/// A long random key, generated once per install. A multi-device server uses it as this phone's
/// private device ID, so every phone gets its own data without signing in.
String _newDeviceKey() {
  final rnd = Random.secure();
  final bytes = List<int>.generate(24, (_) => rnd.nextInt(256));
  return 'app-${base64Url.encode(bytes).replaceAll('=', '')}';
}

class AppState extends ChangeNotifier {
  String serverUrl = '';
  String accessKey = '';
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
    if (serverUrl.isEmpty && defaultServerUrl.isNotEmpty) {
      serverUrl = defaultServerUrl;
      await prefs.setString('serverUrl', serverUrl);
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
    accessKey = key;
    final prefs = await SharedPreferences.getInstance();
    prefs.setString('serverUrl', url);
    prefs.setString('accessKey', key);
    await _connect();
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
      error = e.toString();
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

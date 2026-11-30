import 'package:flutter/services.dart';

/// Bridge to MainActivity.kt: system-wide bubble and phone intents.
class Device {
  static const _channel = MethodChannel('drishti/device');

  static Future<bool> canOverlay() async => await _channel.invokeMethod<bool>('canOverlay') ?? false;
  static Future<void> requestOverlay() => _channel.invokeMethod('requestOverlay');
  static Future<void> startBubble() => _channel.invokeMethod('startBubble');
  static Future<void> stopBubble() => _channel.invokeMethod('stopBubble');

  /// True once if the app was opened by tapping the system bubble.
  static Future<bool> consumeVoiceRequest() async =>
      await _channel.invokeMethod<bool>('consumeVoiceRequest') ?? false;

  /// Opens dialer, SMS, WhatsApp or the Clock app. Returns false if nothing handled it.
  static Future<bool> openUrl(String url) async =>
      await _channel.invokeMethod<bool>('openUrl', url) ?? false;

  static void onVoiceRequested(void Function() callback) {
    _channel.setMethodCallHandler((call) async {
      if (call.method == 'voiceRequested') callback();
    });
  }
}

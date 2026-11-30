import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/app_state.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('an old saved server (expired tunnel) is replaced by the built-in one', () async {
    SharedPreferences.setMockInitialValues({
      'serverUrl': 'https://preparation-shared-rental-superior.trycloudflare.com',
      'accessKey': 'old-shared-password',
      'onboardingDone': true,
    });
    final state = AppState();
    await state.init();
    expect(state.serverUrl, defaultServerUrl);
    expect(state.usingDefaultServer, isTrue);
    expect(state.accessKey.startsWith('app-'), isTrue, reason: 'old shared password replaced by a private device key');
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('serverUrl'), defaultServerUrl);
  });

  test('a server typed in Settings is kept', () async {
    SharedPreferences.setMockInitialValues({
      'serverUrl': 'http://192.168.1.24:8000',
      'accessKey': 'my-home-token',
      'serverCustom': true,
    });
    final state = AppState();
    await state.init();
    expect(state.serverUrl, 'http://192.168.1.24:8000');
    expect(state.accessKey, 'my-home-token');
    expect(state.usingDefaultServer, isFalse);
  });

  test('a fresh install uses the built-in server and its own device key', () async {
    SharedPreferences.setMockInitialValues({});
    final state = AppState();
    await state.init();
    expect(state.serverUrl, defaultServerUrl);
    expect(state.accessKey.startsWith('app-'), isTrue);
  });
}

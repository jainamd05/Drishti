import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'app_state.dart';
import 'theme.dart';
import 'screens/home_screen.dart';
import 'screens/contacts_screen.dart';
import 'screens/tasks_screen.dart';
import 'screens/reminders_screen.dart';
import 'screens/notes_screen.dart';
import 'screens/setup_screen.dart';
import 'screens/onboarding_screen.dart';
import 'widgets/floating_mic.dart';
import 'services/alarms.dart';
import 'voice_controller.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Alarms.init();
  final state = AppState();
  await state.init();
  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider.value(value: state),
        ChangeNotifierProvider(create: (_) => VoiceController(state)),
      ],
      child: const DrishtiApp(),
    ),
  );
}

final _navigatorKey = GlobalKey<NavigatorState>();

class DrishtiApp extends StatelessWidget {
  const DrishtiApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Drishti',
      theme: buildTheme(),
      debugShowCheckedModeBanner: false,
      navigatorKey: _navigatorKey,
      builder: (_, child) => AssistantOverlay(navigatorKey: _navigatorKey, child: child!),
      home: const _Splash(),
      routes: {
        '/home': (_) => const HomeScreen(),
        '/contacts': (_) => const ContactsScreen(),
        '/tasks': (_) => const TasksScreen(),
        '/reminders': (_) => const RemindersScreen(),
        '/notes': (_) => const NotesScreen(),
        '/setup': (_) => const SetupScreen(),
        '/onboarding': (_) => const OnboardingScreen(),
      },
    );
  }
}

class _Splash extends StatefulWidget {
  const _Splash();

  @override
  State<_Splash> createState() => _SplashState();
}

class _SplashState extends State<_Splash> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _navigate());
  }

  void _navigate() {
    final state = context.read<AppState>();
    if (!state.onboardingDone) {
      Navigator.of(context).pushReplacementNamed('/onboarding');
    } else if (state.serverUrl.isEmpty) {
      Navigator.of(context).pushReplacementNamed('/setup');
    } else {
      Navigator.of(context).pushReplacementNamed('/home');
    }
  }

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.visibility, size: 80, color: AppColors.accent),
            SizedBox(height: 16),
            Text('Drishti', style: TextStyle(fontSize: 36, fontWeight: FontWeight.bold, color: AppColors.textPrimary)),
            SizedBox(height: 8),
            Text('दृष्टि', style: TextStyle(fontSize: 24, color: AppColors.textSecondary)),
            SizedBox(height: 32),
            CircularProgressIndicator(color: AppColors.accent),
          ],
        ),
      ),
    );
  }
}

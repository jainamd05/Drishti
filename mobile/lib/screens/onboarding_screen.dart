import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../app_state.dart';
import '../theme.dart';

class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key});

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  int _step = 0;
  String _language = 'en';
  final _nameCtrl = TextEditingController();
  bool _bigText = false;

  final _languages = [
    {'code': 'en', 'label': 'English', 'native': 'English'},
    {'code': 'hi', 'label': 'Hindi', 'native': 'हिन्दी'},
    {'code': 'mr', 'label': 'Marathi', 'native': 'मराठी'},
    {'code': 'gu', 'label': 'Gujarati', 'native': 'ગુજરાતી'},
  ];

  Future<void> _finish() async {
    final state = context.read<AppState>();
    await state.saveSettings(
      name: _nameCtrl.text.trim(),
      lang: _language,
      big: _bigText,
      done: true,
    );
    if (state.serverUrl.isEmpty) {
      if (mounted) Navigator.of(context).pushReplacementNamed('/setup');
      return;
    }
    // Share the onboarding choices with the server so replies use the right name and language.
    try {
      await state.api?.onboard(name: _nameCtrl.text.trim(), language: _language, largerText: _bigText);
    } catch (_) {
      // Not essential: the app still works, and the settings stay on the phone.
    }
    state.refresh();
    if (mounted) Navigator.of(context).pushReplacementNamed('/home');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            children: [
              const SizedBox(height: 32),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: List.generate(3, (i) => Container(
                  margin: const EdgeInsets.symmetric(horizontal: 4),
                  width: i == _step ? 24 : 8,
                  height: 8,
                  decoration: BoxDecoration(
                    color: i == _step ? AppColors.accent : AppColors.surface,
                    borderRadius: BorderRadius.circular(4),
                  ),
                )),
              ),
              const SizedBox(height: 48),
              Expanded(child: _buildStep()),
              const SizedBox(height: 24),
              Row(
                children: [
                  if (_step > 0)
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () => setState(() => _step--),
                        style: OutlinedButton.styleFrom(
                          side: const BorderSide(color: AppColors.accent),
                          foregroundColor: AppColors.accent,
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                        ),
                        child: const Text('Back'),
                      ),
                    ),
                  if (_step > 0) const SizedBox(width: 12),
                  Expanded(
                    flex: 2,
                    child: ElevatedButton(
                      onPressed: _step < 2
                          ? () => setState(() => _step++)
                          : _finish,
                      child: Text(_step < 2 ? 'Next' : 'Get Started'),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildStep() {
    switch (_step) {
      case 0:
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Choose Language', style: Theme.of(context).textTheme.headlineMedium),
            const SizedBox(height: 8),
            const Text('भाषा चुनें / भाषा निवडा', style: TextStyle(color: AppColors.textSecondary)),
            const SizedBox(height: 32),
            ..._languages.map((lang) => GestureDetector(
              onTap: () => setState(() => _language = lang['code']!),
              child: Container(
                margin: const EdgeInsets.only(bottom: 12),
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: _language == lang['code'] ? AppColors.accent.withOpacity(0.2) : AppColors.card,
                  border: Border.all(
                    color: _language == lang['code'] ? AppColors.accent : Colors.transparent,
                    width: 2,
                  ),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    Text(lang['native']!, style: const TextStyle(fontSize: 20)),
                    const SizedBox(width: 12),
                    Text(lang['label']!, style: const TextStyle(color: AppColors.textSecondary)),
                    const Spacer(),
                    if (_language == lang['code'])
                      const Icon(Icons.check_circle, color: AppColors.accent),
                  ],
                ),
              ),
            )),
          ],
        );

      case 1:
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('What\'s your name?', style: Theme.of(context).textTheme.headlineMedium),
            const SizedBox(height: 8),
            const Text('आपका नाम क्या है?', style: TextStyle(color: AppColors.textSecondary)),
            const SizedBox(height: 32),
            TextField(
              controller: _nameCtrl,
              decoration: const InputDecoration(
                labelText: 'Your name',
                hintText: 'e.g. Ramesh, Sunita...',
                prefixIcon: Icon(Icons.person, color: AppColors.accent),
              ),
              textCapitalization: TextCapitalization.words,
              style: const TextStyle(fontSize: 20),
            ),
          ],
        );

      case 2:
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Preferences', style: Theme.of(context).textTheme.headlineMedium),
            const SizedBox(height: 8),
            const Text('सेटिंग्स', style: TextStyle(color: AppColors.textSecondary)),
            const SizedBox(height: 32),
            Card(
              child: SwitchListTile(
                title: const Text('Large Text Mode', style: TextStyle(fontSize: 18)),
                subtitle: const Text('बड़ा टेक्स्ट / मोठा मजकूर'),
                value: _bigText,
                onChanged: (v) => setState(() => _bigText = v),
                activeColor: AppColors.accent,
              ),
            ),
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Voice Mode', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                    const SizedBox(height: 8),
                    const Text('Press the floating mic button to talk to Drishti anytime.', style: TextStyle(color: AppColors.textSecondary)),
                    const SizedBox(height: 8),
                    const Text('आप कभी भी नीचे के माइक बटन को दबाकर बात कर सकते हैं।', style: TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                  ],
                ),
              ),
            ),
          ],
        );

      default:
        return const SizedBox();
    }
  }
}

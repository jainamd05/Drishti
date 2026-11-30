import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../app_state.dart';
import '../theme.dart';

class SetupScreen extends StatefulWidget {
  final bool fromOnboarding;
  const SetupScreen({super.key, this.fromOnboarding = false});

  @override
  State<SetupScreen> createState() => _SetupScreenState();
}

class _SetupScreenState extends State<SetupScreen> {
  final _urlCtrl = TextEditingController();
  final _keyCtrl = TextEditingController();
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final state = context.read<AppState>();
    _urlCtrl.text = state.serverUrl;
    _keyCtrl.text = state.accessKey;
  }

  Future<void> _connect() async {
    final url = _urlCtrl.text.trim();
    final key = _keyCtrl.text.trim();
    if (url.isEmpty) {
      setState(() => _error = 'Please enter server URL');
      return;
    }
    setState(() { _loading = true; _error = null; });
    try {
      await context.read<AppState>().connect(url, key);
      if (mounted) {
        Navigator.of(context).pushReplacementNamed('/home');
      }
    } catch (e) {
      setState(() { _error = 'Connection failed: $e'; });
    }
    setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(height: 48),
              const Icon(Icons.visibility, size: 64, color: AppColors.accent),
              const SizedBox(height: 16),
              Text('Drishti', style: Theme.of(context).textTheme.headlineLarge),
              Text('दृष्टि — Your Digital Family Member', style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 48),
              Text('Server Setup', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 20),
              TextField(
                controller: _urlCtrl,
                decoration: const InputDecoration(
                  labelText: 'Server URL',
                  hintText: 'http://192.168.1.x:8000',
                  prefixIcon: Icon(Icons.cloud, color: AppColors.accent),
                ),
                keyboardType: TextInputType.url,
              ),
              const SizedBox(height: 16),
              TextField(
                controller: _keyCtrl,
                decoration: const InputDecoration(
                  labelText: 'Access Key',
                  hintText: 'Your secret key',
                  prefixIcon: Icon(Icons.key, color: AppColors.accent),
                ),
                obscureText: true,
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(_error!, style: const TextStyle(color: AppColors.error)),
              ],
              const SizedBox(height: 32),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  onPressed: _loading ? null : _connect,
                  child: _loading
                      ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                      : const Text('Connect'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

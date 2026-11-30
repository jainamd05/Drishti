import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../app_state.dart';
import '../theme.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<AppState>().refresh();
    });
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final greeting = _greeting(state.userName, state.language);

    return Scaffold(
      appBar: AppBar(
        title: const Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.visibility, color: AppColors.accent, size: 20),
            SizedBox(width: 8),
            Text('Drishti'),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: () => state.refresh(),
          ),
          IconButton(
            icon: const Icon(Icons.settings),
            onPressed: () => Navigator.of(context).pushNamed('/setup'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: state.refresh,
        color: AppColors.accent,
        child: SingleChildScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildGreeting(context, greeting),
              const SizedBox(height: 20),
              if (state.isLoading && state.data.contacts.isEmpty && state.data.reminders.isEmpty)
                const Center(child: CircularProgressIndicator(color: AppColors.accent))
              else if (state.error != null)
                _buildError(context, state)
              else ...[
                _buildStats(context, state),
                const SizedBox(height: 24),
                _buildNav(context),
                const SizedBox(height: 16),
                Card(
                  child: SwitchListTile(
                    title: const Text('हर स्क्रीन पर गोला'),
                    subtitle: const Text('ऐप के बाहर भी Drishti बुलाएं'),
                    value: state.systemBubble,
                    onChanged: (on) async {
                      final messenger = ScaffoldMessenger.of(context);
                      if (!await state.setSystemBubble(on)) {
                        messenger.showSnackBar(const SnackBar(
                            content: Text('Drishti को "Display over other apps" की अनुमति दें, फिर यह switch दोबारा on करें।')));
                      }
                    },
                  ),
                ),
                const SizedBox(height: 90),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildGreeting(BuildContext context, String greeting) {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [AppColors.surface, AppColors.card],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(greeting, style: Theme.of(context).textTheme.headlineMedium),
                const SizedBox(height: 4),
                const Text('Press the mic button to talk', style: TextStyle(color: AppColors.textSecondary)),
                const Text('बात करने के लिए माइक दबाएं', style: TextStyle(color: AppColors.textSecondary, fontSize: 12)),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: AppColors.accent.withOpacity(0.2),
              shape: BoxShape.circle,
            ),
            child: const Icon(Icons.waving_hand, color: AppColors.accent, size: 32),
          ),
        ],
      ),
    );
  }

  Widget _buildStats(BuildContext context, AppState state) {
    final pendingTasks = state.data.tasks.where((t) => !t.done).length;
    final stats = [
      {'icon': Icons.task_alt, 'label': 'Tasks', 'value': '${state.data.tasks.length}', 'sub': '$pendingTasks pending'},
      {'icon': Icons.alarm, 'label': 'Reminders', 'value': '${state.data.reminders.length}', 'sub': 'active'},
      {'icon': Icons.contacts, 'label': 'Contacts', 'value': '${state.data.contacts.length}', 'sub': 'saved'},
      {'icon': Icons.note, 'label': 'Notes', 'value': '${state.data.notes.length}', 'sub': 'notes'},
    ];

    return GridView.count(
      crossAxisCount: 2,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      crossAxisSpacing: 12,
      mainAxisSpacing: 12,
      childAspectRatio: 1.5,
      children: stats.map((s) => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Icon(s['icon'] as IconData, color: AppColors.accent, size: 24),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(s['value'] as String, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold, color: AppColors.textPrimary)),
                  Text(s['label'] as String, style: const TextStyle(color: AppColors.textSecondary, fontSize: 12)),
                ],
              ),
            ],
          ),
        ),
      )).toList(),
    );
  }

  Widget _buildNav(BuildContext context) {
    final items = [
      {'icon': Icons.contacts, 'label': 'Contacts\nसंपर्क', 'route': '/contacts', 'color': const Color(0xFF2D7DD2)},
      {'icon': Icons.task_alt, 'label': 'Tasks\nकाम', 'route': '/tasks', 'color': const Color(0xFF4CAF50)},
      {'icon': Icons.alarm, 'label': 'Reminders\nयाद दिलाएं', 'route': '/reminders', 'color': const Color(0xFFFF9800)},
      {'icon': Icons.note_alt, 'label': 'Notes\nनोट्स', 'route': '/notes', 'color': const Color(0xFF9C27B0)},
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Quick Access', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        GridView.count(
          crossAxisCount: 2,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          crossAxisSpacing: 12,
          mainAxisSpacing: 12,
          childAspectRatio: 1.4,
          children: items.map((item) => GestureDetector(
            onTap: () => Navigator.of(context).pushNamed(item['route'] as String),
            child: Card(
              child: Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: (item['color'] as Color).withOpacity(0.3), width: 1),
                ),
                padding: const EdgeInsets.all(20),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(item['icon'] as IconData, color: item['color'] as Color, size: 36),
                    const SizedBox(height: 8),
                    Text(item['label'] as String, textAlign: TextAlign.center,
                        style: const TextStyle(fontSize: 13, height: 1.4)),
                  ],
                ),
              ),
            ),
          )).toList(),
        ),
      ],
    );
  }

  Widget _buildError(BuildContext context, AppState state) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            const Icon(Icons.wifi_off, color: AppColors.error, size: 48),
            const SizedBox(height: 12),
            const Text('Cannot connect to server', style: TextStyle(fontSize: 16)),
            const SizedBox(height: 8),
            Text(state.error ?? '', style: const TextStyle(color: AppColors.textSecondary, fontSize: 12), textAlign: TextAlign.center),
            const SizedBox(height: 16),
            ElevatedButton(onPressed: state.refresh, child: const Text('Retry')),
            if (!state.usingDefaultServer)
              TextButton(
                onPressed: state.useDefaultServer,
                child: const Text('Use Drishti server', style: TextStyle(color: AppColors.accent)),
              ),
            TextButton(
              onPressed: () => Navigator.of(context).pushNamed('/setup'),
              child: const Text('Change Server', style: TextStyle(color: AppColors.textSecondary)),
            ),
          ],
        ),
      ),
    );
  }

  String _greeting(String name, String lang) {
    final hour = DateTime.now().hour;
    final part = hour < 12 ? 'morning' : hour < 17 ? 'afternoon' : 'evening';
    final greetings = {
      'en': {'morning': 'Good Morning', 'afternoon': 'Good Afternoon', 'evening': 'Good Evening'},
      'hi': {'morning': 'सुप्रभात', 'afternoon': 'नमस्ते', 'evening': 'शुभ संध्या'},
      'mr': {'morning': 'सुप्रभात', 'afternoon': 'नमस्कार', 'evening': 'शुभ संध्या'},
      'gu': {'morning': 'સુપ્રભાત', 'afternoon': 'નમસ્તે', 'evening': 'શુભ સાંજ'},
    };
    final g = (greetings[lang] ?? greetings['en']!)[part]!;
    return name.isNotEmpty ? '$g, $name!' : '$g!';
  }
}

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../app_state.dart';
import '../models.dart';
import '../theme.dart';

class TasksScreen extends StatelessWidget {
  const TasksScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final tasks = context.watch<AppState>().data.tasks;
    final pending = tasks.where((t) => !t.done).toList();
    final done = tasks.where((t) => t.done).toList();

    return Scaffold(
      appBar: AppBar(title: const Text('Tasks / काम')),
      body: tasks.isEmpty
          ? _empty()
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                if (pending.isNotEmpty) ...[
                  _sectionHeader('Pending (${pending.length})', AppColors.warning),
                  ...pending.map((t) => _TaskCard(task: t)),
                  const SizedBox(height: 8),
                ],
                if (done.isNotEmpty) ...[
                  _sectionHeader('Done (${done.length})', AppColors.success),
                  ...done.map((t) => _TaskCard(task: t)),
                ],
              ],
            ),
    );
  }

  Widget _empty() => const Center(
    child: Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(Icons.task_alt, size: 64, color: AppColors.textSecondary),
        SizedBox(height: 16),
        Text('No tasks yet', style: TextStyle(color: AppColors.textSecondary)),
        Text('अभी कोई काम नहीं', style: TextStyle(color: AppColors.textSecondary, fontSize: 13)),
        SizedBox(height: 8),
        Text('Say "Add task buy vegetables"', style: TextStyle(color: AppColors.textSecondary, fontSize: 12)),
      ],
    ),
  );

  Widget _sectionHeader(String text, Color color) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Text(text, style: TextStyle(color: color, fontWeight: FontWeight.bold, fontSize: 14)),
  );
}

class _TaskCard extends StatelessWidget {
  final Task task;
  const _TaskCard({required this.task});

  Color get _priorityColor {
    switch (task.priority) {
      case 'high': return AppColors.error;
      case 'low': return AppColors.success;
      default: return AppColors.warning;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        leading: Container(
          width: 4,
          height: 40,
          decoration: BoxDecoration(color: _priorityColor, borderRadius: BorderRadius.circular(2)),
        ),
        title: Text(
          task.title,
          style: TextStyle(
            decoration: task.done ? TextDecoration.lineThrough : null,
            color: task.done ? AppColors.textSecondary : AppColors.textPrimary,
          ),
        ),
        subtitle: Row(
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
              decoration: BoxDecoration(
                color: _priorityColor.withOpacity(0.15),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(task.priority, style: TextStyle(color: _priorityColor, fontSize: 11)),
            ),
            if (task.dueDate != null) ...[
              const SizedBox(width: 8),
              Text(task.dueDate!, style: const TextStyle(color: AppColors.textSecondary, fontSize: 12)),
            ],
          ],
        ),
        trailing: Icon(
          task.done ? Icons.check_circle : Icons.radio_button_unchecked,
          color: task.done ? AppColors.success : AppColors.textSecondary,
        ),
      ),
    );
  }
}

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../app_state.dart';
import '../models.dart';
import '../theme.dart';

class NotesScreen extends StatelessWidget {
  const NotesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final notes = context.watch<AppState>().data.notes;

    return Scaffold(
      appBar: AppBar(title: const Text('Notes / नोट्स')),
      body: notes.isEmpty
          ? const Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.note, size: 64, color: AppColors.textSecondary),
                  SizedBox(height: 16),
                  Text('No notes yet', style: TextStyle(color: AppColors.textSecondary)),
                  Text('अभी कोई नोट नहीं', style: TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                  SizedBox(height: 8),
                  Text('Say "Note: buy vegetables from market"', style: TextStyle(color: AppColors.textSecondary, fontSize: 12)),
                ],
              ),
            )
          : ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: notes.length,
              itemBuilder: (ctx, i) => _NoteCard(note: notes[i]),
            ),
    );
  }
}

class _NoteCard extends StatelessWidget {
  final Note note;
  const _NoteCard({required this.note});

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(note.content, style: Theme.of(context).textTheme.bodyLarge),
            if (note.createdAt != null) ...[
              const SizedBox(height: 8),
              Row(
                children: [
                  const Icon(Icons.calendar_today, size: 12, color: AppColors.textSecondary),
                  const SizedBox(width: 4),
                  Text(note.createdAt!, style: const TextStyle(color: AppColors.textSecondary, fontSize: 12)),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

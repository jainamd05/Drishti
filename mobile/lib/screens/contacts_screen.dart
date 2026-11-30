import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';
import '../app_state.dart';
import '../models.dart';
import '../theme.dart';

class ContactsScreen extends StatelessWidget {
  const ContactsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final contacts = context.watch<AppState>().data.contacts;

    return Scaffold(
      appBar: AppBar(title: const Text('Contacts / संपर्क')),
      body: contacts.isEmpty
          ? _empty(context)
          : ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: contacts.length,
              itemBuilder: (ctx, i) => _ContactCard(contact: contacts[i]),
            ),
    );
  }

  Widget _empty(BuildContext ctx) => const Center(
    child: Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(Icons.contacts, size: 64, color: AppColors.textSecondary),
        SizedBox(height: 16),
        Text('No contacts yet', style: TextStyle(color: AppColors.textSecondary)),
        Text('अभी कोई संपर्क नहीं', style: TextStyle(color: AppColors.textSecondary, fontSize: 13)),
        SizedBox(height: 8),
        Text('Say "Add contact Ramesh 9876543210"', style: TextStyle(color: AppColors.textSecondary, fontSize: 12)),
      ],
    ),
  );
}

class _ContactCard extends StatelessWidget {
  final Contact contact;
  const _ContactCard({required this.contact});

  @override
  Widget build(BuildContext context) {
    final initials = contact.name.trim().split(' ')
        .take(2).map((w) => w.isNotEmpty ? w[0].toUpperCase() : '').join();

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            CircleAvatar(
              radius: 28,
              backgroundColor: AppColors.accent.withOpacity(0.2),
              child: Text(initials, style: const TextStyle(color: AppColors.accent, fontSize: 18, fontWeight: FontWeight.bold)),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(contact.name, style: Theme.of(context).textTheme.titleMedium),
                  if (contact.relation != null)
                    Text(contact.relation!, style: const TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                  if (contact.phone != null)
                    Text(contact.phone!, style: const TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                ],
              ),
            ),
            if (contact.phone != null)
              IconButton(
                icon: const Icon(Icons.call, color: AppColors.success),
                onPressed: () => launchUrl(Uri.parse('tel:${contact.phone}')),
                tooltip: 'Call',
              ),
            if (contact.whatsapp != null || contact.phone != null)
              IconButton(
                icon: const Icon(Icons.message, color: Color(0xFF25D366)),
                onPressed: () {
                  launchUrl(Uri.parse('https://wa.me/${contact.whatsapp}'), mode: LaunchMode.externalApplication);
                },
                tooltip: 'WhatsApp',
              ),
          ],
        ),
      ),
    );
  }
}

import 'dart:convert';
import 'package:intl/intl.dart';

String _str(Object? v) => v?.toString() ?? '';

String? _pretty(Object? iso) {
  final d = DateTime.tryParse(_str(iso));
  return d == null ? null : DateFormat('d MMM, h:mm a').format(d);
}

class Contact {
  final String id;
  final String name;
  final String? phone;
  final String? relation;
  final bool pinned;

  Contact({required this.id, required this.name, this.phone, this.relation, this.pinned = false});

  String? get whatsapp {
    final n = phone?.replaceAll(RegExp(r'[^0-9]'), '');
    if (n == null || n.isEmpty) return null;
    return n.length == 10 ? '91$n' : n;
  }

  factory Contact.fromJson(Map<String, dynamic> j) => Contact(
    id: _str(j['id']),
    name: _str(j['name']),
    phone: _str(j['phone']).isEmpty ? null : _str(j['phone']),
    relation: _str(j['relationship']).isEmpty ? null : _str(j['relationship']),
    pinned: j['pinned'] == 1 || j['pinned'] == true,
  );
}

class Task {
  final String id;
  final String title;
  final bool done;
  final String priority;
  final String? dueDate;

  Task({required this.id, required this.title, required this.done, required this.priority, this.dueDate});

  factory Task.fromJson(Map<String, dynamic> j) => Task(
    id: _str(j['id']),
    title: _str(j['title']),
    done: j['status'] == 'done',
    priority: _str(j['priority']),
    dueDate: _pretty(j['due_at']),
  );
}

class Reminder {
  final String id;
  final String title;
  final String status;
  /// Next time it should ring, in the phone's local time.
  final DateTime? due;
  final Map<String, dynamic>? rule;

  Reminder({required this.id, required this.title, required this.status, this.due, this.rule});

  String? get time => due == null ? null : DateFormat('d MMM, h:mm a').format(due!);
  String? get recurrence => rule?['freq']?.toString();

  factory Reminder.fromJson(Map<String, dynamic> j) {
    var rule = j['recurrence'];
    if (rule is String && rule.isNotEmpty) {
      try { rule = jsonDecode(rule); } catch (_) { rule = null; }
    }
    return Reminder(
      id: _str(j['id']),
      title: _str(j['title']),
      status: _str(j['status']),
      due: DateTime.tryParse(_str(j['snoozed_until'] ?? j['due_at'])),
      rule: rule is Map ? Map<String, dynamic>.from(rule) : null,
    );
  }
}

class Note {
  final String id;
  final String content;
  final String? createdAt;

  Note({required this.id, required this.content, this.createdAt});

  factory Note.fromJson(Map<String, dynamic> j) {
    final title = _str(j['title']);
    final body = _str(j['body']);
    return Note(
      id: _str(j['id']),
      content: [title, if (body != title) body].where((s) => s.isNotEmpty).join('\n'),
      createdAt: _pretty(j['created_at']),
    );
  }
}

class AppData {
  final List<Contact> contacts;
  final List<Task> tasks;
  final List<Reminder> reminders;
  final List<Note> notes;

  AppData({required this.contacts, required this.tasks, required this.reminders, required this.notes});

  factory AppData.empty() => AppData(contacts: [], tasks: [], reminders: [], notes: []);

  static List<T> _list<T>(Object? raw, T Function(Map<String, dynamic>) f) =>
      (raw as List? ?? []).map((e) => f(Map<String, dynamic>.from(e))).toList();

  factory AppData.fromJson(Map<String, dynamic> j) => AppData(
    contacts: _list(j['contacts'], Contact.fromJson),
    tasks: _list(j['tasks'], Task.fromJson),
    reminders: _list(j['reminders'], Reminder.fromJson).where((r) => r.status == 'active').toList(),
    notes: _list(j['notes'], Note.fromJson),
  );
}

import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/models.dart';

void main() {
  test('reads the field names the backend sends', () {
    final data = AppData.fromJson({
      'contacts': [{'id': 'c', 'name': 'Ramesh', 'phone': '9876543210', 'relationship': 'son'}],
      'tasks': [{'id': 't', 'title': 'Milk', 'status': 'done', 'priority': 'normal'}],
      'reminders': [
        {'id': 'r', 'title': 'Dawai', 'status': 'active', 'due_at': '2026-12-01T08:00',
         'recurrence': {'freq': 'daily', 'interval': 1, 'times': ['08:00']}},
        {'id': 'old', 'title': 'Old', 'status': 'done', 'due_at': '2026-01-01T08:00'},
      ],
      'notes': [{'id': 'n', 'title': 'Sabzi', 'body': 'Sabzi laani hai'}],
    });
    expect(data.contacts.single.whatsapp, '919876543210');
    expect(data.tasks.single.done, isTrue);
    expect(data.reminders.single.due, DateTime(2026, 12, 1, 8));
    expect(data.reminders.single.recurrence, 'daily');
    expect(data.notes.single.content, 'Sabzi\nSabzi laani hai');
  });
}

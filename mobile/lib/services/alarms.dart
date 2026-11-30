import 'dart:typed_data';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;
import '../models.dart';

/// Rings reminders on the phone itself, so they fire even with the app closed or offline.
class Alarms {
  static final _plugin = FlutterLocalNotificationsPlugin();
  static bool _ready = false;

  static Future<void> init() async {
    tzdata.initializeTimeZones();
    await _plugin.initialize(const InitializationSettings(
      android: AndroidInitializationSettings('@mipmap/ic_launcher'),
    ));
    await _plugin
        .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
        ?.requestNotificationsPermission();
    _ready = true;
  }

  static final _details = NotificationDetails(
    android: AndroidNotificationDetails(
      'drishti_alarm',
      'Reminder alarms',
      channelDescription: 'Medicine and other reminders',
      importance: Importance.max,
      priority: Priority.max,
      category: AndroidNotificationCategory.alarm,
      audioAttributesUsage: AudioAttributesUsage.alarm,
      sound: const UriAndroidNotificationSound('content://settings/system/alarm_alert'),
      fullScreenIntent: true,
      // FLAG_INSISTENT: keep ringing until the notification is opened or dismissed.
      additionalFlags: Int32List.fromList(<int>[4]),
    ),
  );

  // FNV-1a: ids must stay the same across app restarts.
  static int _id(String key) {
    var h = 0x811c9dc5;
    for (final c in key.codeUnits) {
      h = ((h ^ c) * 0x01000193) & 0x7fffffff;
    }
    return h;
  }

  static Future<void> sync(List<Reminder> reminders) async {
    if (!_ready) return;
    final wanted = <int>{};
    final now = DateTime.now();

    Future<void> schedule(Reminder r, String key, DateTime at, [DateTimeComponents? repeat]) async {
      final id = _id('${r.id}|$key');
      wanted.add(id);
      try {
        await _plugin.zonedSchedule(
          id,
          'Reminder / याद दिलाना',
          r.title,
          tz.TZDateTime.from(at, tz.UTC),
          _details,
          androidScheduleMode: AndroidScheduleMode.alarmClock,
          uiLocalNotificationDateInterpretation: UILocalNotificationDateInterpretation.absoluteTime,
          matchDateTimeComponents: repeat,
        );
      } catch (e) {
        debugPrint('Could not schedule ${r.title}: $e');
      }
    }

    for (final r in reminders) {
      final due = r.due;
      if (due == null) continue;
      final rule = r.rule;
      final everyOne = (rule?['interval'] ?? 1) == 1 && rule?['until'] == null;
      final times = (rule?['times'] as List?)?.map((t) => t.toString().split(':').map(int.parse).toList());

      if (everyOne && times != null && (rule?['freq'] == 'daily' || rule?['freq'] == 'weekly')) {
        final weekly = rule!['freq'] == 'weekly';
        // Backend weekdays are 0=Monday; Dart's are 1=Monday.
        final days = weekly ? (rule['weekdays'] as List).map((d) => (d as int) + 1).toList() : [0];
        for (final t in times) {
          for (final day in days) {
            var at = DateTime(now.year, now.month, now.day, t[0], t[1]);
            while (!at.isAfter(now) || at.isBefore(due) || (weekly && at.weekday != day)) {
              at = DateTime(at.year, at.month, at.day + 1, t[0], t[1]);
            }
            await schedule(r, '${t[0]}:${t[1]}:$day', at,
                weekly ? DateTimeComponents.dayOfWeekAndTime : DateTimeComponents.time);
          }
        }
      } else if (due.isAfter(now)) {
        await schedule(r, 'once', due);
      }
    }

    // Only drop alarms still waiting; one that is ringing right now stays.
    for (final p in await _plugin.pendingNotificationRequests()) {
      if (!wanted.contains(p.id)) await _plugin.cancel(p.id);
    }
  }
}

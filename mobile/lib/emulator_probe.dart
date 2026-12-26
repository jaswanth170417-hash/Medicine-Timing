import 'package:flutter/widgets.dart';
import 'package:timezone/data/latest.dart' as tz;
import 'services/alerts.dart';
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  tz.initializeTimeZones();
  runApp(const SizedBox());
  final alerts = Alerts();
  await alerts.testReminder();
  await alerts.testSoundNow();
}

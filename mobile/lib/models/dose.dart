import '../services/api.dart';

import 'package:timezone/timezone.dart' as tz;

String day(DateTime d) =>
    [d.year, d.month, d.day].map((n) => n.toString().padLeft(2, '0')).join('-');

class Dose {
  final RowData data;
  final DateTime due;
  Dose(this.data, tz.Location zone)
    : due = tz.TZDateTime.from(DateTime.parse(data['due']), zone);
  bool get open => ['upcoming', 'pending'].contains(data['status']);
  String get label => "${data['medicine__name']} · ${data['dosage']}";
  String get id => data['id'];
}

bool low(RowData m) =>
    m['archived'] == false && m['remaining'] <= m['threshold'];

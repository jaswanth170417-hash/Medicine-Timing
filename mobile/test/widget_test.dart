import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:material_ui/material_ui.dart';
import 'package:medtime/main.dart';
import 'package:medtime/state/session.dart';
import 'package:medtime/models/dose.dart';
import 'package:timezone/timezone.dart' as tz;
import 'package:timezone/data/latest.dart' as zones;

void main() {
  zones.initializeTimeZones();
  testWidgets('Reveal and hide a typed password without losing it', (t) async {
    final s = Session()..ready = true;
    await t.pumpWidget(
      ChangeNotifierProvider.value(value: s, child: const MedicineApp()),
    );
    await t.tap(find.text('Sign in'));
    await t.pumpAndSettle();
    final field = find.byType(EditableText).last;
    await t.enterText(field, 'temporary input');
    for (final toggle in ['Show password', 'Hide password']) {
      expect(
        t.widget<EditableText>(field).obscureText,
        toggle == 'Show password',
      );
      await t.tap(find.byTooltip(toggle));
      await t.pumpAndSettle();
      expect(t.widget<EditableText>(field).controller.text, 'temporary input');
    }
    expect(t.widget<EditableText>(field).obscureText, true);
    await t.pumpWidget(const SizedBox());
  });
  test('account zone and terminal status', () {
    final d = Dose({
      'due': '2026-01-01T22:30:00Z',
      'status': 'taken',
    }, tz.getLocation('Asia/Kolkata'));
    expect(day(d.due), '2026-01-02');
    expect(d.open, false);
    expect(low({'remaining': 2, 'threshold': 2, 'archived': false}), true);
  });
  for (final width in [320.0, 800.0]) {
    testWidgets('Dashboard and editor at $width', (t) async {
      t.view.physicalSize = Size(width, 720);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final s = Session()
        ..ready = true
        ..profile = {'timezone': 'UTC', 'theme': 'light'}
        ..summary = {
          'low_stock': 0,
          'counts': {'taken': 0, 'missed': 0, 'skipped': 0},
        };
      await t.pumpWidget(
        ChangeNotifierProvider.value(value: s, child: const MedicineApp()),
      );
      expect(find.text('0 taken'), findsOneWidget);
      await t.tap(find.text('Add medicine'));
      await t.pumpAndSettle();
      expect(find.text('Medicine type'), findsOneWidget);
      expect(t.takeException(), isNull);
      await t.pumpWidget(const SizedBox());
    });
  }
}

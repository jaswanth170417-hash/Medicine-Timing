import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:medtime/main.dart';
import 'package:medtime/models/dose.dart';
import 'package:medtime/screens/account.dart';
import 'package:medtime/screens/guide.dart';
import 'package:medtime/screens/helper.dart';
import 'package:medtime/screens/medicines.dart';
import 'package:medtime/screens/timeline.dart';
import 'package:medtime/state/session.dart';
import 'package:provider/provider.dart';
import 'package:timezone/data/latest.dart' as zones;
import 'package:timezone/timezone.dart' as tz;

void main() {
  zones.initializeTimeZones();
  testWidgets('Reveal and hide a typed password without losing it', (t) async {
    final s = Session()..ready = true;
    await t.pumpWidget(
      ChangeNotifierProvider.value(value: s, child: const MedicineApp()),
    );
    await t.tap(find.text('Get started'));
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('Sign in'));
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
  for (final width in [320.0, 390.0, 800.0]) {
    testWidgets('Calendar, profile, medicines, helper and history at $width', (
      t,
    ) async {
      t.view.physicalSize = Size(width, 760);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final s = Session()
        ..ready = true
        ..profile = {
          'full_name': 'Demo',
          'email': 'example@example.org',
          'timezone': 'UTC',
          'theme': 'dark',
        }
        ..meds = [
          {
            'name': 'Example',
            'category': 'Tablet',
            'dosage': '5mg',
            'frequency': 'Once daily',
            'remaining': 2,
            'initial': 10,
            'threshold': 3,
            'archived': false,
            'paused': false,
            'schedules': [],
            'id': '1',
          },
        ];
      for (final screen in [
        const Timeline(true, calendar: true),
        const Timeline(true),
        const Medicines(),
        const Account(),
        const Guide(),
        AiHelper(onBack: () {}),
      ]) {
        await t.pumpWidget(
          ChangeNotifierProvider.value(
            value: s,
            child: MaterialApp(
              theme: ThemeData.dark(),
              home: screen is Guide || screen is AiHelper
                  ? Scaffold(body: screen)
                  : Scaffold(
                      body: SingleChildScrollView(
                        padding: const EdgeInsets.all(16),
                        child: screen,
                      ),
                    ),
            ),
          ),
        );
        await t.pump(const Duration(milliseconds: 300));
        expect(t.takeException(), isNull);
      }
      await t.pumpWidget(const SizedBox());
    });
  }
  for (final width in [320.0, 800.0]) {
    testWidgets('Dashboard and editor at $width', (t) async {
      t.view.physicalSize = Size(width, 720);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final s = Session()
        ..ready = true
        ..profile = {
          'full_name': 'Robert Fox',
          'timezone': 'UTC',
          'theme': 'light',
        }
        ..summary = {
          'low_stock': 0,
          'counts': {'taken': 0, 'missed': 0, 'skipped': 0},
        };
      await t.pumpWidget(
        ChangeNotifierProvider.value(value: s, child: const MedicineApp()),
      );
      expect(find.text('0 taken'), findsOneWidget);
      await t.ensureVisible(find.text('Add medicine').last);
      await t.pumpAndSettle();
      await t.tap(find.text('Add medicine').last);
      await t.pumpAndSettle();
      expect(find.text('Medicine type *'), findsOneWidget);
      await t.tap(find.byTooltip('Choose Medicine type'));
      await t.pumpAndSettle();
      await t.tap(find.text('Capsule'));
      await t.pumpAndSettle();
      expect(find.text('Capsule'), findsOneWidget);
      expect(t.takeException(), isNull);
      await t.pumpWidget(const SizedBox());
    });
  }
}

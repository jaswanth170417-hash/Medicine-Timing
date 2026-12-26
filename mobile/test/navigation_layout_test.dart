import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:medtime/widgets/design_system.dart';

void main() {
  testWidgets('Bottom navigation leaves the page visible on a small screen', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(320, 640));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    const bodyKey = Key('page body');
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: const SizedBox.expand(key: bodyKey),
          bottomNavigationBar: FloatingPillNav(
            selectedIndex: 0,
            items: const [
              (Icons.home, Icons.home, 'Home'),
              (Icons.calendar_today, Icons.calendar_today, 'Calendar'),
              (Icons.medication, Icons.medication, 'Medicines'),
              (Icons.help, Icons.help, 'AI Helper'),
              (Icons.settings, Icons.settings, 'Settings'),
            ],
            onTap: (_) {},
          ),
        ),
      ),
    );

    final bar = find.byType(FloatingPillNav);
    expect(tester.getSize(bar).height, lessThan(110));
    expect(tester.getSize(find.byKey(bodyKey)).height, greaterThan(500));
    expect(tester.takeException(), isNull);
  });
}

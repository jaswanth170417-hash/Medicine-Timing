import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:medtime/widgets/paged_column.dart';

void main() {
  testWidgets('PagedColumn renders at most twenty records and navigates',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: PagedColumn(
            count: 21,
            itemBuilder: (_, i) => Text('Record $i'),
          ),
        ),
      ),
    ));
    expect(find.text('Record 0'), findsOneWidget);
    expect(find.text('Record 19'), findsOneWidget);
    expect(find.text('Record 20'), findsNothing);
    await tester.ensureVisible(find.text('Next'));
    await tester.tap(find.text('Next'));
    await tester.pumpAndSettle();
    expect(find.text('Record 0'), findsNothing);
    expect(find.text('Record 20'), findsOneWidget);
    expect(find.text('Page 2 of 2'), findsOneWidget);
  });
}

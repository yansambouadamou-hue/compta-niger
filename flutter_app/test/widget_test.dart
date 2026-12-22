import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_app/main.dart';

void main() {
  testWidgets('Affiche l ecran de connexion', (WidgetTester tester) async {
    await tester.pumpWidget(const ComptaNigerApp());
    expect(find.text('Connexion — Compta Niger'), findsOneWidget);
  });
}

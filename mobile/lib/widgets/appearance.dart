import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/session.dart';

class AppearanceButton extends StatelessWidget {
  const AppearanceButton({super.key});
  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final s = context.watch<Session>();
    return IconButton(
      tooltip: dark ? 'Switch to light mode' : 'Switch to dark mode',
      icon: AnimatedSwitcher(
        duration: const Duration(milliseconds: 180),
        child: Icon(
          dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined,
          key: ValueKey(dark),
        ),
      ),
      onPressed: s.busy
          ? null
          : () => s.run(() async {
              final mode = dark ? 'light' : 'dark';
              if (s.signed) {
                s.profile = await s.api.call(
                  'profile/',
                  method: 'PATCH',
                  body: {'theme': mode},
                );
              }
              s.localTheme = mode;
              await s.api.vault.write(key: 'appearance', value: mode);
            }),
    );
  }
}

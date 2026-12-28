import 'package:flutter/services.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/api.dart';
import '../state/session.dart';
import '../widgets/appearance.dart';
import '../widgets/design_system.dart';
import '../widgets/editor.dart';
import '../widgets/insights.dart';

Future<void> verify(BuildContext c, String kind) async {
  final s = c.read<Session>();
  final path = 'identity/$kind/';
  final login = !s.signed;
  final ok = login
      ? await edit(
          c,
          'Send SMS code',
          {'mobile': ''},
          (s, d, _) =>
              s.api.submit(path, d.cast<String, String>(), '/$path?check=1'),
        )
      : await s.run(() => s.api.submit(path, {}, '/$path?check=1'));
  if (ok && c.mounted) {
    final verified = await edit(c, 'Verify $kind', {'code': ''}, (
      s,
      d,
      _,
    ) async {
      if (!RegExp(r'^[0-9]{4,10}$').hasMatch(d['code'])) {
        throw 'Enter a valid code.';
      }
      await s.api.submit(
        path,
        d.cast<String, String>(),
        login ? '/dashboard/' : '/profile/',
      );
      if (login) await s.sync();
    });
    if (verified && c.mounted) {
      ScaffoldMessenger.of(c)
          .showSnackBar(const SnackBar(content: Text('Verified')));
    }
  }
}

class Welcome extends StatelessWidget {
  const Welcome({super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final register in [false, true])
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: FilledButton.icon(
              icon: Icon(register ? Icons.person_add_alt : Icons.login),
              style: register
                  ? FilledButton.styleFrom(
                      backgroundColor: MedPalette.isDark(c)
                          ? MedPalette.darkTile
                          : MedPalette.lightMint,
                      foregroundColor: MedPalette.isDark(c)
                          ? MedPalette.mint
                          : MedPalette.deepTeal,
                    )
                  : null,
              onPressed: register && s.api.options['signup_browser_required'] != false
                  ? () async {
                      final opened = await launchUrl(
                        Uri.parse('$site/register/'),
                        mode: LaunchMode.externalApplication,
                      );
                      if (c.mounted) {
                        ScaffoldMessenger.of(c).showSnackBar(SnackBar(
                          content: Text(opened
                              ? 'Create your account in the browser, then return here to sign in.'
                              : 'Open the website registration page in your browser.'),
                        ));
                      }
                    }
                  : () => edit(
                c,
                register ? 'Create account' : 'Sign in',
                {
                  if (register) ...{'full_name': '', 'mobile': ''},
                  'email': '',
                  'password': '',
                  if (register) ...{
                    'confirm_password': '',
                    'consent': false,
                  } else
                    'remember': true,
                },
                (s, d, _) async {
                  if (d['email'].toString().trim().isEmpty ||
                      d['password'].toString().isEmpty) {
                    throw 'Enter your email and password.';
                  }
                  if (register && d['password'] != d['confirm_password']) {
                    throw 'Passwords must match.';
                  }
                  if (register &&
                      d['password'] != d['password'].toString().trim()) {
                    throw 'Remove spaces at the start or end of your new password.';
                  }
                  final payload = {...d}
                    ..remove('confirm_password')
                    ..remove('remember');
                  s.api.remember = register || d['remember'] == true;
                  await s.api.clear();
                  await s.api.init();
                  await s.api.post(
                    register ? 'auth/register/' : 'auth/login/',
                    payload,
                  );
                  try {
                    await s.sync();
                  } catch (_) {
                    if (!s.api.signed) rethrow;
                    throw register
                        ? 'Account created. Sync failed. Sign in with the same email and password.'
                        : 'Signed in, but sync failed. Check your connection and retry.';
                  }
                },
              ),
              label: Text(register ? 'Create account' : 'Sign in'),
            ),
          ),
        if ((s.api.options['google_id'] ?? '') != '')
          OutlinedButton(
            onPressed: () => s.run(() async {
              final google = GoogleSignIn.instance;
              await google.initialize(
                serverClientId: s.api.options['google_id'],
              );
              final account = await google.authenticate();
              await s.api.submit('identity/google/', {
                'credential': account.authentication.idToken ?? '',
              }, '/dashboard/');
              await s.sync();
            }),
            child: const Text('Sign in with Google'),
          ),
        if (s.api.options['sms_enabled'] == true)
          TextButton(
            onPressed: () => verify(c, 'mobile'),
            child: const Text('Use SMS code'),
          ),
        TextButton(
          onPressed: () async {
            final ok = await edit(c, 'Send reset link', {'email': ''}, (
              s,
              d,
              _,
            ) async {
              await s.api.init();
              await s.api.submit(
                'password/reset/',
                d.cast<String, String>(),
                '/password/reset/sent/',
              );
            });
            if (ok && c.mounted) {
              ScaffoldMessenger.of(c).showSnackBar(
                const SnackBar(
                  content: Text(
                    'If eligible, follow the link in your email to choose a new password.',
                  ),
                ),
              );
            }
          },
          child: const Text('Forgot password?'),
        ),
      ],
    );
  }
}

class Account extends StatelessWidget {
  const Account({super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    final p = s.profile;
    final te = s.telugu;

    Widget item(
      IconData icon,
      String text,
      VoidCallback tap, {
      bool danger = false,
      Widget? trailing,
    }) =>
        ListTile(
          leading: Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(13),
              color: danger
                  ? const Color(0xffffece8)
                  : MedPalette.tileBg(c),
            ),
            child: Icon(
              icon,
              size: 20,
              color: danger
                  ? MedPalette.coral
                  : MedPalette.primaryText(c),
            ),
          ),
          title: Text(
            text,
            style: TextStyle(
              fontWeight: FontWeight.w600,
              color: danger ? MedPalette.coral : MedPalette.primaryText(c),
            ),
          ),
          onTap: tap,
          trailing: trailing ?? const Icon(Icons.chevron_right_rounded),
        );

    Widget group(List<Widget> children) => Container(
          margin: const EdgeInsets.only(bottom: 14),
          padding: const EdgeInsets.symmetric(vertical: 6),
          decoration: BoxDecoration(
            color: MedPalette.cardBg(c),
            borderRadius: BorderRadius.circular(26),
            boxShadow: MedPalette.softShadow(c),
          ),
          child: Column(children: children),
        );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Header row matching Settings aesthetic
        Padding(
          padding: const EdgeInsets.only(top: 6, bottom: 16),
          child: Row(
            children: [
              Text(
                te ? 'సెట్టింగ్స్' : 'Settings',
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 25,
                  fontWeight: FontWeight.w600,
                  letterSpacing: -0.4,
                ),
              ),
              const Spacer(),
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.16),
                  shape: BoxShape.circle,
                ),
                child: const IconTheme(
                  data: IconThemeData(color: Colors.white, size: 20),
                  child: AppearanceButton(),
                ),
              ),
            ],
          ),
        ),
        // Elevated user profile card
        Container(
          margin: const EdgeInsets.only(bottom: 16),
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: MedPalette.cardBg(c),
            borderRadius: BorderRadius.circular(28),
            boxShadow: MedPalette.softShadow(c),
          ),
          child: Row(
            children: [
              Portrait(p, radius: 28),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      (p['full_name'] ?? 'Member').toString(),
                      style: TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w700,
                        color: MedPalette.primaryText(c),
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      "${p['email'] ?? ''}\n${p['timezone'] ?? ''}",
                      style: TextStyle(
                        fontSize: 12.5,
                        height: 1.4,
                        color: MedPalette.secondaryText(c),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        // Reminders & Preferences card
        group([
          SwitchListTile(
            secondary: Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(13),
                color: MedPalette.lightMint,
              ),
              child: const Icon(
                Icons.notifications_active_outlined,
                color: MedPalette.deepTeal,
                size: 20,
              ),
            ),
            title: Text(
              te ? 'పరికర అలారాలు' : 'Device reminders',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            subtitle: Text(
              !s.enabled
                  ? 'Enable notifications and allow Alarms & reminders when prompted.'
                  : s.alarmStatus,
              style: const TextStyle(fontSize: 12.5),
            ),
            value: s.enabled,
            onChanged: (v) => s.run(() async {
              await s.setReminders(v);
            }),
          ),
          if (s.enabled) ...[
            ListTile(
              title: Text(s.backgroundReady ? 'Background refresh requested' : 'Open the app to refresh'),
              subtitle: const Text('Battery restrictions, offline mode and force stop can delay updates.'),
            ),
            item(Icons.music_note_rounded, te ? 'అలారం శబ్దం' : 'Custom alarm sound', () async {
              await s.run(() async {
                await s.alerts.init();
                await const MethodChannel('medicine/alarm_settings').invokeMethod<void>('open');
              });
            }),
            item(Icons.volume_up_rounded, 'Test alarm sound now', () async {
              final ok = await s.run(s.alerts.testSoundNow);
              if (!ok || !c.mounted) return;
              ScaffoldMessenger.of(c).showSnackBar(
                const SnackBar(
                  content: Text('Alarm sound triggered — swipe notification to stop.'),
                ),
              );
            }),
            item(Icons.alarm_rounded, 'Test reminder in 1 minute', () async {
              final ok = await s.run(s.alerts.testReminder);
              if (!ok || !c.mounted) return;
              ScaffoldMessenger.of(c).showSnackBar(
                SnackBar(
                  content: Text(
                    s.alerts.exact
                        ? 'Alarm clock test scheduled. Lock your phone and check in one minute.'
                        : 'Test scheduled. Enable Alarms & reminders for exact alarm ringing.',
                  ),
                ),
              );
            }),
          ],
          item(
            Icons.language_rounded,
            te ? 'భాష: తెలుగు' : 'Language: English',
            () => s.changeLanguage(!s.telugu),
            trailing: Text(
              te ? 'English' : 'తెలుగు',
              style: const TextStyle(
                color: MedPalette.primaryTeal,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ]),
        // Account settings group
        group([
          item(
            Icons.manage_accounts_outlined,
            'Edit profile & privacy',
            () => edit(
              c,
              'Save profile',
              {
                for (final k in [
                  'full_name',
                  'email',
                  'mobile',
                  'timezone',
                  'private_alerts',
                  'email_alerts',
                  'theme',
                ])
                  k: p[k],
                'current_password': '',
              },
              (s, d, _) async {
                if (d['current_password'] == '') d.remove('current_password');
                await s.api.call('profile/', method: 'PATCH', body: d);
                await s.sync();
              },
            ),
          ),
          item(
            Icons.open_in_browser_rounded,
            'Website sign-in',
            () => launchUrl(Uri.parse('$site/login/')),
          ),
          item(
            Icons.mark_email_read_outlined,
            'Verify email',
            () => verify(c, 'email'),
          ),
          if (s.api.options['sms_enabled'] == true)
            item(
              Icons.sms_outlined,
              'Verify mobile',
              () => verify(c, 'mobile'),
            ),
          item(
            Icons.lock_outline_rounded,
            'Change password',
            () => edit(
              c,
              'Change password',
              {
                'old_password': '',
                'new_password1': '',
                'new_password2': '',
              },
              (s, d, _) => s.api.submit(
                'password/change/',
                d.cast<String, String>(),
                '/profile/',
              ),
            ),
          ),
        ]),
        // Support & Danger zone
        group([
          item(
            Icons.policy_outlined,
            'Privacy policy',
            () => launchUrl(Uri.parse('$site/privacy/')),
          ),
          item(
            Icons.help_outline_rounded,
            'Help & support',
            () => launchUrl(Uri.parse('$site/#contact')),
          ),
          item(
            Icons.logout_rounded,
            'Sign out',
            () => s.run(() async {
              try {
                await s.api.post('auth/logout/', {});
              } finally {
                await s.forget();
              }
            }),
          ),
          item(
            Icons.delete_outline_rounded,
            'Delete account',
            () async {
              if (await confirm(
                    c,
                    'Permanently delete your website account and all records?',
                  ) &&
                  c.mounted) {
                await edit(c, 'Delete permanently', {'password': ''}, (
                  s,
                  d,
                  _,
                ) async {
                  await s.api.submit(
                    'profile/delete/',
                    d.cast<String, String>(),
                    '/',
                  );
                  await s.forget();
                });
              }
            },
            danger: true,
          ),
        ]),
      ],
    );
  }
}

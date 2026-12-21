# Medicine-Timing for Android

Native Flutter client for the existing Medicine-Timing Django service. Package `com.medicinetiming.medtime`. This directory is excluded from the website Docker image. The app has no database credentials, parallel user table or WebView.

## Install

Use the signed APK from the release build on an Android 7.0+ test device. Open it in Files, grant the installer permission if needed, install and revoke that permission afterwards. Use the AAB for a Google Play internal testing track. Use the existing member login. Staff accounts are intentionally excluded.

## Build on Windows

Use Flutter stable 3.50.3 with Dart 3.14.3, JDK 17 or a compatible Android Studio JBR, Android SDK platform 37, build tools and NDK 28.2.13676358. From this directory run

    flutter doctor -v
    flutter pub get
    flutter analyze
    flutter test
    flutter run

Release signing uses the private local file android/upload.jks (alias upload) and android/key.properties containing a single password property shared by the key and store. Back both up securely outside Git before Play enrollment. Reuse the existing signing key for updates. For a NEW application only, generate a PKCS12 upload key interactively with keytool and set the matching password locally. Never commit either file.

    flutter build apk --release
    flutter build appbundle --release

Find the outputs under build/app/outputs/flutter-apk and build/app/outputs/bundle/release.

## Connection and security

Deploy the Django changes in this repository with the existing environment and migrations. The HTTPS origin lives in lib/services/api.dart. Django owns Supabase access, permissions, stock accounting and schedule generation. The existing core migration 0001 restricts public table access and enables RLS. Check the deployed PostgreSQL policies independently before release. The app stores session cookies in Android secure storage, sends the CSRF header and origin, and disables automatic redirects and cleartext traffic. Session rotation uses auth/refresh on startup. Logout clears local credentials and notifications even on a network error. A failed offline logout cannot revoke the server session.

API v1 supplies registration, login, settings, medicines, summaries and paginated dose records. The new inventory/<medicine UUID>/add/ POST accepts positive units and expected balance. A stale balance returns 409. Website forms handle contact challenges, password changes, deletion and reset requests. Reset links open Django's existing secure password form in the browser. Email depends on the deployed provider and verified sender. SMS needs Twilio Verify. Google needs the server client ID and an Android OAuth registration for the package and signing certificate. No OAuth secret belongs here.

## Using reminders

Set the profile time zone before adding schedules. Enter prescribed times in 24-hour format. Enable device reminders in Profile and allow Android notifications. Alerts use the server's absolute due times, including snoozes, and the next 200 upcoming events within the next 14 days. Android may delay inexact alarms. Open the app regularly and after website changes to refresh. It syncs on launch, foreground return, pull-to-refresh and every minute on the active home screens. A disconnected device can show stale alerts. Low-stock alerts appear on sync. Private alerts hide names and doses by default. Open the app to log doses. No FCM server or continuous background sync is configured. Keep an independent reminder for time-critical medication.

## Release checks

Use a staging account and isolated database. Compare website and app after edits in both directions, including photo upload, weekly schedules, snoozing, taken/skipped doses, stock correction, refill and deletion. Test reset delivery, contact verification, sign-out, expired sessions, notification denial, reboot, offline recovery and daylight-saving changes on real devices. Check platform permissions, Play Data safety declarations, signing backups and notification timing before distribution. Do not use production medical records as fixtures.

## MedTime redesign

Deploy the accompanying core/api.py changes with this client for the optional profile photo flag, original stock quantity and member-only stock history. GET /api/v1/inventory/<medicine UUID>/add/ returns the newest refills and corrections first. No schema change is required. With food is stored as a prefix in the existing instructions field. Progress compares stock with initial quantity and caps at 100%. The chart uses recorded outcomes, excluding upcoming and pending doses. Monthly figures cover this month to date. The client keeps session cookies in memory only if Remember me is switched off.

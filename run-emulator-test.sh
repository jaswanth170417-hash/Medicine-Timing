set -eu
pkg=com.medicinetiming.medtime
adb install -r Medicine-Timing-1.2.5-emulator.apk
adb shell am start -W -n "$pkg/.MainActivity"
sleep 15
adb shell pidof "$pkg"
adb exec-out screencap -p > startup.png
adb uninstall "$pkg"
adb install mobile/build/app/outputs/flutter-apk/app-debug.apk
adb shell pm grant "$pkg" android.permission.POST_NOTIFICATIONS
adb shell appops set "$pkg" SCHEDULE_EXACT_ALARM allow
adb shell am start -W -n "$pkg/.MainActivity"
sleep 8
adb shell dumpsys notification --noredact | grep -E "NotificationRecord.*pkg=$pkg .*id=502 "
adb shell input keyevent 223
sleep 70
adb shell dumpsys notification --noredact | grep -E "NotificationRecord.*pkg=$pkg .*id=501 "

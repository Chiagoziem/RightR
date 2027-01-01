import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rightr/theme/app_theme.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('defaults to light when the system preference is light', () async {
    SharedPreferences.setMockInitialValues({});
    final controller = ThemeController(platformBrightness: Brightness.light);
    await controller.load();
    expect(controller.preference, AppThemePreference.light);
    expect(controller.themeMode, ThemeMode.light);
  });

  test('uses dark on first launch when the system is dark', () async {
    SharedPreferences.setMockInitialValues({});
    final controller = ThemeController(platformBrightness: Brightness.dark);
    await controller.load();
    expect(controller.preference, AppThemePreference.dark);
  });

  test('persists a manual theme choice', () async {
    SharedPreferences.setMockInitialValues({});
    final controller = ThemeController(platformBrightness: Brightness.light);
    await controller.load();
    await controller.setPreference(AppThemePreference.system);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString(ThemeController.preferenceKey), 'system');
    expect(controller.themeMode, ThemeMode.system);
  });
}

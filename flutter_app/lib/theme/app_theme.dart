import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

enum AppThemePreference { system, light, dark }

class BrandColors {
  static const Color canvasDark = Color(0xFF0C0F14);
  static const Color surfaceDark = Color(0xFF121720);
  static const Color borderDark = Color(0xFF1B2330);
  static const Color canvasLight = Color(0xFFF7F9FB);
  static const Color surfaceLight = Color(0xFFFFFFFF);
  static const Color borderLight = Color(0xFFE2E8F0);
  static const Color inkLight = Color(0xFF0F172A);
  static const Color emerald = Color(0xFF1B7A4B);
  static const Color forest = Color(0xFF1E8E5A);
  static const Color teal = Color(0xFF137A7F);
  static const Color royal = Color(0xFF0F4C9C);
  static const Color cobalt = Color(0xFF1A66C4);
}

@immutable
class BrandGradientExtension extends ThemeExtension<BrandGradientExtension> {
  const BrandGradientExtension({required this.accent});

  final LinearGradient accent;

  static const BrandGradientExtension brand = BrandGradientExtension(
    accent: LinearGradient(
      colors: [
        BrandColors.emerald,
        BrandColors.forest,
        BrandColors.teal,
        BrandColors.royal,
        BrandColors.cobalt,
      ],
    ),
  );

  @override
  BrandGradientExtension copyWith({LinearGradient? accent}) {
    return BrandGradientExtension(accent: accent ?? this.accent);
  }

  @override
  BrandGradientExtension lerp(
    ThemeExtension<BrandGradientExtension>? other,
    double t,
  ) {
    if (other is! BrandGradientExtension) {
      return this;
    }
    return BrandGradientExtension(
      accent: LinearGradient.lerp(accent, other.accent, t) ?? accent,
    );
  }
}

ThemeData get lightTheme {
  final scheme = ColorScheme.fromSeed(
    seedColor: BrandColors.emerald,
    brightness: Brightness.light,
    primary: BrandColors.emerald,
    secondary: BrandColors.cobalt,
    surface: BrandColors.surfaceLight,
    onSurface: BrandColors.inkLight,
  );
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    colorScheme: scheme,
    scaffoldBackgroundColor: BrandColors.canvasLight,
    canvasColor: BrandColors.canvasLight,
    cardColor: BrandColors.surfaceLight,
    dividerColor: BrandColors.borderLight,
    appBarTheme: const AppBarTheme(
      backgroundColor: BrandColors.surfaceLight,
      foregroundColor: BrandColors.inkLight,
      elevation: 0,
      scrolledUnderElevation: 0,
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: BrandColors.surfaceLight,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: BrandColors.borderLight),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: BrandColors.borderLight),
      ),
    ),
    extensions: const [BrandGradientExtension.brand],
  );
}

ThemeData get darkTheme {
  final scheme = ColorScheme.fromSeed(
    seedColor: BrandColors.forest,
    brightness: Brightness.dark,
    primary: const Color(0xFF3DDC97),
    onPrimary: BrandColors.canvasDark,
    secondary: const Color(0xFF7EB6FF),
    onSecondary: BrandColors.canvasDark,
    surface: BrandColors.surfaceDark,
    onSurface: const Color(0xFFE8EEF6),
    onSurfaceVariant: const Color(0xFFC5D0DE),
  );
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    colorScheme: scheme,
    scaffoldBackgroundColor: BrandColors.canvasDark,
    canvasColor: BrandColors.canvasDark,
    cardColor: BrandColors.surfaceDark,
    dividerColor: BrandColors.borderDark,
    appBarTheme: const AppBarTheme(
      backgroundColor: BrandColors.surfaceDark,
      foregroundColor: Color(0xFFE8EEF6),
      elevation: 0,
      scrolledUnderElevation: 0,
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(foregroundColor: const Color(0xFF7EB6FF)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: const Color(0xFFE8EEF6),
        side: const BorderSide(color: Color(0xFF7EB6FF)),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: const Color(0xFF3DDC97),
        foregroundColor: BrandColors.canvasDark,
      ),
    ),
    iconTheme: const IconThemeData(color: Color(0xFFE8EEF6)),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: BrandColors.surfaceDark,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: BrandColors.borderDark),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: BrandColors.borderDark),
      ),
    ),
    extensions: const [BrandGradientExtension.brand],
  );
}

class ThemeController extends ChangeNotifier {
  ThemeController({
    this._preferences,
    Brightness? platformBrightness,
  }) : _platformBrightness =
           platformBrightness ??
           WidgetsBinding.instance.platformDispatcher.platformBrightness;

  static const String preferenceKey = 'rightr.theme_mode';

  SharedPreferences? _preferences;
  final Brightness _platformBrightness;
  AppThemePreference _preference = AppThemePreference.light;
  bool _loaded = false;

  AppThemePreference get preference => _preference;
  bool get isLoaded => _loaded;

  ThemeMode get themeMode {
    switch (_preference) {
      case AppThemePreference.system:
        return ThemeMode.system;
      case AppThemePreference.light:
        return ThemeMode.light;
      case AppThemePreference.dark:
        return ThemeMode.dark;
    }
  }

  Brightness resolvedBrightness(Brightness platformBrightness) {
    switch (_preference) {
      case AppThemePreference.light:
        return Brightness.light;
      case AppThemePreference.dark:
        return Brightness.dark;
      case AppThemePreference.system:
        return platformBrightness;
    }
  }

  Future<void> load() async {
    _preferences ??= await SharedPreferences.getInstance();
    final stored = _preferences!.getString(preferenceKey);
    if (stored == null) {
      _preference = _platformBrightness == Brightness.dark
          ? AppThemePreference.dark
          : AppThemePreference.light;
      await _preferences!.setString(preferenceKey, _preference.name);
    } else {
      _preference = AppThemePreference.values.firstWhere(
        (value) => value.name == stored,
        orElse: () => AppThemePreference.light,
      );
    }
    _loaded = true;
    notifyListeners();
  }

  Future<void> setPreference(AppThemePreference preference) async {
    _preference = preference;
    _preferences ??= await SharedPreferences.getInstance();
    await _preferences!.setString(preferenceKey, preference.name);
    notifyListeners();
  }

  Future<void> cyclePreference() async {
    final next = switch (_preference) {
      AppThemePreference.system => AppThemePreference.light,
      AppThemePreference.light => AppThemePreference.dark,
      AppThemePreference.dark => AppThemePreference.system,
    };
    await setPreference(next);
  }
}

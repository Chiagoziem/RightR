import 'package:material_ui/material_ui.dart';

import 'screens/workspace_screen.dart';
import 'state/workspace_controller.dart';
import 'theme/app_theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final themeController = ThemeController();
  await themeController.load();
  final workspaceController = WorkspaceController();
  await workspaceController.bootstrap();
  runApp(
    RightRApp(
      themeController: themeController,
      workspaceController: workspaceController,
    ),
  );
}

class RightRApp extends StatelessWidget {
  const RightRApp({
    super.key,
    required this.themeController,
    required this.workspaceController,
  });

  final ThemeController themeController;
  final WorkspaceController workspaceController;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: themeController,
      builder: (context, _) {
        return MaterialApp(
          title: 'RightR',
          debugShowCheckedModeBanner: false,
          theme: lightTheme,
          darkTheme: darkTheme,
          themeMode: themeController.themeMode,
          home: WorkspaceScreen(
            controller: workspaceController,
            themeController: themeController,
          ),
        );
      },
    );
  }
}

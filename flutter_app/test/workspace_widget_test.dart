import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rightr/screens/workspace_screen.dart';
import 'package:rightr/services/api_client.dart';
import 'package:rightr/state/workspace_controller.dart';
import 'package:rightr/theme/app_theme.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _StubAdapter implements HttpClientAdapter {
  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    if (options.path == '/health') {
      return _json({'status': 'ok', 'postgres': true, 'pgvector': true});
    }
    if (options.path == '/settings/provider') {
      return _json({
        'active_provider': 'gemini',
        'gemini_model': 'gemini-2.0-flash',
        'ollama_model': 'qwen3:4b',
        'ollama_base_url': 'http://localhost:11434',
        'has_gemini_key': false,
        'source': 'database',
      });
    }
    if (options.path == '/ingest/adapters') {
      return _json({
        'adapters': [
          {
            'adapter_key': 'example_site',
            'label': 'Example HTML novel site',
            'selectors': {
              'chapter_list': 'ul.chapter-list a',
              'chapter_content': '#chapter-content',
              'chapter_title': 'h1',
            },
          },
        ],
      });
    }
    if (options.path == '/novels') {
      return _json([]);
    }
    return _json({'detail': 'Not Found'}, status: 404);
  }

  @override
  void close({bool force = false}) {}
}

ResponseBody _json(Object body, {int status = 200}) {
  return ResponseBody.fromString(
    jsonEncode(body),
    status,
    headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    },
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('shows onboarding banners for an empty unconfigured workspace', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final dio = Dio(BaseOptions(baseUrl: ApiClient.defaultBaseUrl));
    dio.httpClientAdapter = _StubAdapter();
    final controller = WorkspaceController(apiClient: ApiClient(dio: dio));
    final themeController = ThemeController(platformBrightness: Brightness.light);
    await themeController.load();
    await tester.runAsync(controller.refreshAll);

    await tester.binding.setSurfaceSize(const Size(1400, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      MaterialApp(
        theme: lightTheme,
        home: WorkspaceScreen(
          controller: controller,
          themeController: themeController,
        ),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(find.text('RightR'), findsOneWidget);
    expect(find.text('Backend healthy'), findsOneWidget);
    expect(find.text('Unconfigured'), findsOneWidget);
    expect(find.textContaining('No reference novels are ingested yet'), findsOneWidget);
    expect(find.textContaining('No LLM provider is configured'), findsOneWidget);
    expect(find.text('Ingest Novel'), findsOneWidget);
    expect(find.text('Generate Scene'), findsOneWidget);

    await tester.tap(find.text('Ingest Novel'));
    await tester.pump();
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    await tester.pump(Duration.zero);
    expect(find.text('Ingest reference novel'), findsOneWidget);
    expect(find.textContaining('example_site'), findsWidgets);

    await tester.tap(find.text('Cancel'));
    await tester.pump();
    await tester.pump(Duration.zero);
  });
}

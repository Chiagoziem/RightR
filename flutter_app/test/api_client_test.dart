import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rightr/models/models.dart';
import 'package:rightr/services/api_client.dart';

class _StubAdapter implements HttpClientAdapter {
  _StubAdapter(this.handler);

  final Future<ResponseBody> Function(RequestOptions options) handler;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) {
    return handler(options);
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
  test('reads health and adapters from the backend', () async {
    final dio = Dio(BaseOptions(baseUrl: ApiClient.defaultBaseUrl));
    dio.httpClientAdapter = _StubAdapter((options) async {
      if (options.path == '/health') {
        return _json({'status': 'ok', 'postgres': true, 'pgvector': true});
      }
      if (options.path == '/ingest/adapters') {
        return _json({
          'adapters': [
            {
              'adapter_key': 'example_site',
              'label': 'Example HTML novel site',
              'selectors': {'chapter_list': 'a'},
            },
          ],
        });
      }
      return _json({'detail': 'missing'}, status: 404);
    });

    final client = ApiClient(dio: dio);
    final health = await client.getHealth();
    expect(health.isHealthy, isTrue);
    final adapters = await client.listAdapters();
    expect(adapters.single.adapterKey, 'example_site');
  });

  test('treats missing optional novel endpoints as an empty library', () async {
    final dio = Dio(BaseOptions(baseUrl: ApiClient.defaultBaseUrl));
    dio.httpClientAdapter = _StubAdapter((options) async {
      return _json({'detail': 'Not Found'}, status: 404);
    });
    final client = ApiClient(dio: dio);
    expect(await client.listNovels(), isEmpty);
    expect(await client.listChapters('novel-1'), isEmpty);
    expect(await client.listStyleRules('novel-1'), isEmpty);
    expect(await client.getChapter('chapter-1'), isNull);
  });

  test('surfaces backend error details', () async {
    final dio = Dio(BaseOptions(baseUrl: ApiClient.defaultBaseUrl));
    dio.httpClientAdapter = _StubAdapter((options) async {
      return _json({'detail': 'GEMINI_API_KEY is not set'}, status: 400);
    });
    final client = ApiClient(dio: dio);
    expect(
      () => client.generateScene(
        novelId: 'novel-1',
        bulletPoints: const ['Open on the harbor'],
      ),
      throwsA(
        isA<ApiFailure>().having(
          (error) => error.message,
          'message',
          'GEMINI_API_KEY is not set',
        ),
      ),
    );
  });
}

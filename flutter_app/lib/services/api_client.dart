import 'package:dio/dio.dart';

import '../models/models.dart';

class ApiClient {
  ApiClient({String? baseUrl, Dio? dio})
    : _dio =
          dio ??
          Dio(
            BaseOptions(
              baseUrl: _normalizeBaseUrl(baseUrl ?? defaultBaseUrl),
              connectTimeout: const Duration(seconds: 8),
              receiveTimeout: const Duration(seconds: 120),
              sendTimeout: const Duration(seconds: 30),
              headers: const {'Accept': 'application/json'},
            ),
          );

  static const String defaultBaseUrl = 'http://127.0.0.1:8000';

  final Dio _dio;

  String get baseUrl => _dio.options.baseUrl;

  void updateBaseUrl(String baseUrl) {
    _dio.options.baseUrl = _normalizeBaseUrl(baseUrl);
  }

  Future<HealthStatus> getHealth() async {
    try {
      final response = await _dio.get<dynamic>('/health');
      return HealthStatus.fromJson(_asMap(response.data));
    } on DioException catch (error) {
      return HealthStatus.unavailable(_messageFrom(error));
    }
  }

  Future<List<AdapterInfo>> listAdapters() async {
    final response = await _get('/ingest/adapters');
    final payload = _asMap(response.data);
    final adapters = payload['adapters'];
    if (adapters is! List) {
      return const [];
    }
    return adapters
        .whereType<Map>()
        .map((item) => AdapterInfo.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  Future<IngestResult> runIngest(IngestRequest request) async {
    final response = await _post(
      '/ingest/run',
      data: request.toJson(),
      receiveTimeout: const Duration(minutes: 10),
    );
    return IngestResult.fromJson(_asMap(response.data));
  }

  Future<List<Novel>> listNovels() async {
    try {
      final response = await _get('/novels');
      return _asMapList(response.data).map(Novel.fromJson).toList();
    } on ApiFailure catch (error) {
      if (error.missingEndpoint) {
        return const [];
      }
      rethrow;
    }
  }

  Future<List<Chapter>> listChapters(String novelId) async {
    try {
      final response = await _get('/novels/$novelId/chapters');
      return _asMapList(response.data).map(Chapter.fromJson).toList();
    } on ApiFailure catch (error) {
      if (error.missingEndpoint) {
        return const [];
      }
      rethrow;
    }
  }

  Future<Chapter?> getChapter(String chapterId) async {
    try {
      final response = await _get('/chapters/$chapterId');
      return Chapter.fromJson(_asMap(response.data));
    } on ApiFailure catch (error) {
      if (error.missingEndpoint) {
        return null;
      }
      rethrow;
    }
  }

  Future<ProviderSettings> getProviderSettings() async {
    try {
      final response = await _get('/settings/provider');
      return ProviderSettings.fromJson(_asMap(response.data));
    } on ApiFailure catch (error) {
      if (error.missingEndpoint || error.unavailable) {
        return ProviderSettings.unconfigured();
      }
      rethrow;
    }
  }

  Future<ProviderSettings> patchProviderSettings({
    String? activeProvider,
    String? geminiModel,
    String? ollamaModel,
    String? ollamaBaseUrl,
  }) async {
    final response = await _dio.patch<dynamic>(
      '/settings/provider',
      data: {
        'active_provider': ?activeProvider,
        'gemini_model': ?geminiModel,
        'ollama_model': ?ollamaModel,
        'ollama_base_url': ?ollamaBaseUrl,
      },
    ).catchError((Object error) {
      throw _failureFrom(error);
    });
    return ProviderSettings.fromJson(_asMap(response.data));
  }

  Future<SceneGenerateResult> generateScene({
    required String novelId,
    required List<String> bulletPoints,
    String? chapterId,
    String? sceneTag,
    String? notes,
  }) async {
    final response = await _post(
      '/scenes/generate',
      data: {
        'novel_id': novelId,
        'bullet_points': bulletPoints,
        'chapter_id': ?chapterId,
        'scene_tag': ?sceneTag,
        if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
      },
    );
    return SceneGenerateResult.fromJson(_asMap(response.data));
  }

  Future<ApproveResult> approveChapter({
    required String chapterId,
    required String finalText,
    String? title,
    bool extractRules = true,
  }) async {
    final response = await _post(
      '/chapters/$chapterId/approve',
      data: {
        'final_text': finalText,
        'extract_rules': extractRules,
        if (title != null && title.trim().isNotEmpty) 'title': title.trim(),
      },
    );
    return ApproveResult.fromJson(_asMap(response.data));
  }

  Future<List<StyleRule>> listStyleRules(String novelId) async {
    try {
      final response = await _get('/novels/$novelId/style-rules');
      return _asMapList(response.data).map(StyleRule.fromJson).toList();
    } on ApiFailure catch (error) {
      if (error.missingEndpoint) {
        return const [];
      }
      rethrow;
    }
  }

  Future<StyleRule?> disableStyleRule(String ruleId) async {
    try {
      final response = await _dio.delete<dynamic>('/style-rules/$ruleId');
      return StyleRule.fromJson(_asMap(response.data));
    } on DioException catch (error) {
      final failure = _failureFrom(error);
      if (failure.missingEndpoint) {
        return null;
      }
      throw failure;
    }
  }

  Future<void> deleteStyleRule({
    required String novelId,
    required String ruleId,
  }) async {
    try {
      await _post(
        '/style-rules/prune',
        data: {
          'novel_id': novelId,
          'delete_ids': [ruleId],
        },
      );
    } on ApiFailure catch (error) {
      if (error.missingEndpoint) {
        await disableStyleRule(ruleId);
        return;
      }
      rethrow;
    }
  }

  Future<Response<dynamic>> _get(String path) async {
    try {
      return await _dio.get<dynamic>(path);
    } on DioException catch (error) {
      throw _failureFrom(error);
    }
  }

  Future<Response<dynamic>> _post(
    String path, {
    Object? data,
    Duration? receiveTimeout,
  }) async {
    try {
      return await _dio.post<dynamic>(
        path,
        data: data,
        options: receiveTimeout == null
            ? null
            : Options(receiveTimeout: receiveTimeout),
      );
    } on DioException catch (error) {
      throw _failureFrom(error);
    }
  }

  ApiFailure _failureFrom(Object error) {
    if (error is ApiFailure) {
      return error;
    }
    if (error is DioException) {
      final status = error.response?.statusCode;
      return ApiFailure(
        _messageFrom(error),
        statusCode: status,
        unavailable:
            error.type == DioExceptionType.connectionError ||
            error.type == DioExceptionType.connectionTimeout,
      );
    }
    return ApiFailure(error.toString());
  }

  String _messageFrom(DioException error) {
    final data = error.response?.data;
    if (data is Map && data['detail'] != null) {
      final detail = data['detail'];
      if (detail is String) {
        return detail;
      }
      return detail.toString();
    }
    if (error.type == DioExceptionType.connectionError ||
        error.type == DioExceptionType.connectionTimeout) {
      return 'Cannot reach the RightR backend at $baseUrl';
    }
    return error.message ?? 'Request failed';
  }

  static String _normalizeBaseUrl(String value) {
    final trimmed = value.trim();
    if (trimmed.endsWith('/')) {
      return trimmed.substring(0, trimmed.length - 1);
    }
    return trimmed.isEmpty ? defaultBaseUrl : trimmed;
  }

  static Map<String, dynamic> _asMap(Object? data) {
    if (data is Map<String, dynamic>) {
      return data;
    }
    if (data is Map) {
      return Map<String, dynamic>.from(data);
    }
    return <String, dynamic>{};
  }

  static List<Map<String, dynamic>> _asMapList(Object? data) {
    if (data is List) {
      return data
          .whereType<Map>()
          .map((item) => Map<String, dynamic>.from(item))
          .toList();
    }
    if (data is Map && data['items'] is List) {
      return _asMapList(data['items']);
    }
    return const [];
  }
}

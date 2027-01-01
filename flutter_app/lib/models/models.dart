class HealthStatus {
  const HealthStatus({
    required this.status,
    required this.postgres,
    required this.pgvector,
    this.detail,
  });

  final String status;
  final bool postgres;
  final bool pgvector;
  final String? detail;

  bool get isHealthy => status == 'ok' && postgres && pgvector;

  factory HealthStatus.fromJson(Map<String, dynamic> json) {
    return HealthStatus(
      status: json['status']?.toString() ?? 'unknown',
      postgres: json['postgres'] == true,
      pgvector: json['pgvector'] == true,
      detail: json['detail']?.toString(),
    );
  }

  factory HealthStatus.unavailable(String detail) {
    return HealthStatus(
      status: 'unavailable',
      postgres: false,
      pgvector: false,
      detail: detail,
    );
  }
}

class AdapterInfo {
  const AdapterInfo({
    required this.adapterKey,
    required this.label,
    required this.selectors,
    this.className,
  });

  final String adapterKey;
  final String label;
  final Map<String, String> selectors;
  final String? className;

  factory AdapterInfo.fromJson(Map<String, dynamic> json) {
    final rawSelectors = json['selectors'];
    final selectors = <String, String>{};
    if (rawSelectors is Map) {
      rawSelectors.forEach((key, value) {
        selectors[key.toString()] = value.toString();
      });
    }
    return AdapterInfo(
      adapterKey: json['adapter_key']?.toString() ?? '',
      label: json['label']?.toString() ?? json['adapter_key']?.toString() ?? '',
      selectors: selectors,
      className: json['class_name']?.toString(),
    );
  }
}

class IngestRequest {
  const IngestRequest({
    required this.adapterKey,
    required this.novelUrl,
    required this.title,
    this.chapterLimit,
    this.selectorOverride,
  });

  final String adapterKey;
  final String novelUrl;
  final String title;
  final int? chapterLimit;
  final Map<String, String>? selectorOverride;

  Map<String, dynamic> toJson() {
    return {
      'adapter_key': adapterKey,
      'novel_url': novelUrl,
      'title': title,
      if (chapterLimit != null) 'chapter_limit': chapterLimit,
      if (selectorOverride != null && selectorOverride!.isNotEmpty)
        'selector_override': selectorOverride,
    };
  }
}

class IngestResult {
  const IngestResult({
    required this.novelId,
    required this.adapterKey,
    required this.chaptersIngested,
    required this.chunksInserted,
    required this.chunksSkipped,
  });

  final String novelId;
  final String adapterKey;
  final int chaptersIngested;
  final int chunksInserted;
  final int chunksSkipped;

  factory IngestResult.fromJson(Map<String, dynamic> json) {
    return IngestResult(
      novelId: json['novel_id']?.toString() ?? '',
      adapterKey: json['adapter_key']?.toString() ?? '',
      chaptersIngested: _asInt(json['chapters_ingested']),
      chunksInserted: _asInt(json['chunks_inserted']),
      chunksSkipped: _asInt(json['chunks_skipped']),
    );
  }
}

class Novel {
  const Novel({
    required this.id,
    required this.title,
    this.sourceUrl,
    this.adapterKey,
    this.isCanon = false,
    this.chapterCount = 0,
  });

  final String id;
  final String title;
  final String? sourceUrl;
  final String? adapterKey;
  final bool isCanon;
  final int chapterCount;

  factory Novel.fromJson(Map<String, dynamic> json) {
    return Novel(
      id: json['id']?.toString() ?? '',
      title: json['title']?.toString() ?? 'Untitled novel',
      sourceUrl: json['source_url']?.toString(),
      adapterKey: json['adapter_key']?.toString(),
      isCanon: json['is_canon'] == true,
      chapterCount: _asInt(json['chapter_count']),
    );
  }
}

class Chapter {
  const Chapter({
    required this.id,
    required this.novelId,
    required this.chapterIndex,
    this.title,
    this.rawText,
    this.rawDraft,
    this.status = 'draft',
  });

  final String id;
  final String novelId;
  final int chapterIndex;
  final String? title;
  final String? rawText;
  final String? rawDraft;
  final String status;

  String get displayTitle {
    final named = title?.trim();
    if (named != null && named.isNotEmpty) {
      return named;
    }
    return 'Chapter $chapterIndex';
  }

  String get editorText {
    final draft = rawDraft?.trim();
    if (draft != null && draft.isNotEmpty) {
      return rawDraft!;
    }
    return rawText ?? '';
  }

  factory Chapter.fromJson(Map<String, dynamic> json) {
    return Chapter(
      id: json['id']?.toString() ?? json['chapter_id']?.toString() ?? '',
      novelId: json['novel_id']?.toString() ?? '',
      chapterIndex: _asInt(json['chapter_index'], fallback: 0),
      title: json['title']?.toString(),
      rawText: json['raw_text']?.toString(),
      rawDraft: json['raw_draft']?.toString(),
      status: json['status']?.toString() ?? 'draft',
    );
  }
}

class StyleRule {
  const StyleRule({
    required this.id,
    required this.ruleText,
    required this.active,
    this.novelId,
    this.sourceChapterId,
  });

  final String id;
  final String ruleText;
  final bool active;
  final String? novelId;
  final String? sourceChapterId;

  factory StyleRule.fromJson(Map<String, dynamic> json) {
    return StyleRule(
      id: json['id']?.toString() ?? '',
      ruleText: json['rule_text']?.toString() ?? '',
      active: json['active'] != false,
      novelId: json['novel_id']?.toString(),
      sourceChapterId: json['source_chapter_id']?.toString(),
    );
  }
}

class ProviderSettings {
  const ProviderSettings({
    required this.activeProvider,
    required this.geminiModel,
    required this.ollamaModel,
    required this.ollamaBaseUrl,
    required this.hasGeminiKey,
    this.source,
  });

  final String activeProvider;
  final String geminiModel;
  final String ollamaModel;
  final String ollamaBaseUrl;
  final bool hasGeminiKey;
  final String? source;

  bool get isConfigured {
    if (activeProvider == 'ollama') {
      return ollamaBaseUrl.trim().isNotEmpty && ollamaModel.trim().isNotEmpty;
    }
    return hasGeminiKey;
  }

  String get pillLabel {
    if (!isConfigured) {
      return 'Unconfigured';
    }
    if (activeProvider == 'ollama') {
      return 'Ollama $ollamaModel';
    }
    return 'Gemini';
  }

  factory ProviderSettings.fromJson(Map<String, dynamic> json) {
    return ProviderSettings(
      activeProvider: json['active_provider']?.toString() ?? 'gemini',
      geminiModel: json['gemini_model']?.toString() ?? 'gemini-2.0-flash',
      ollamaModel: json['ollama_model']?.toString() ?? 'qwen3:4b',
      ollamaBaseUrl:
          json['ollama_base_url']?.toString() ?? 'http://localhost:11434',
      hasGeminiKey: json['has_gemini_key'] == true,
      source: json['source']?.toString(),
    );
  }

  factory ProviderSettings.unconfigured() {
    return const ProviderSettings(
      activeProvider: 'gemini',
      geminiModel: 'gemini-2.0-flash',
      ollamaModel: 'qwen3:4b',
      ollamaBaseUrl: 'http://localhost:11434',
      hasGeminiKey: false,
    );
  }
}

class SceneGenerateResult {
  const SceneGenerateResult({
    required this.chapterId,
    required this.rawDraft,
    required this.providerUsed,
    required this.retrievedChunkIds,
  });

  final String chapterId;
  final String rawDraft;
  final String providerUsed;
  final List<String> retrievedChunkIds;

  factory SceneGenerateResult.fromJson(Map<String, dynamic> json) {
    final ids = json['retrieved_chunk_ids'];
    return SceneGenerateResult(
      chapterId: json['chapter_id']?.toString() ?? '',
      rawDraft: json['raw_draft']?.toString() ?? '',
      providerUsed: json['provider_used']?.toString() ?? '',
      retrievedChunkIds: ids is List
          ? ids.map((item) => item.toString()).toList()
          : const [],
    );
  }
}

class ApproveResult {
  const ApproveResult({
    required this.chapterId,
    required this.status,
    required this.canonChunks,
    required this.newRules,
  });

  final String chapterId;
  final String status;
  final int canonChunks;
  final List<StyleRule> newRules;

  factory ApproveResult.fromJson(Map<String, dynamic> json) {
    final rules = json['new_rules'];
    return ApproveResult(
      chapterId: json['chapter_id']?.toString() ?? '',
      status: json['status']?.toString() ?? '',
      canonChunks: _asInt(json['canon_chunks']),
      newRules: rules is List
          ? rules
                .whereType<Map>()
                .map((item) => StyleRule.fromJson(Map<String, dynamic>.from(item)))
                .toList()
          : const [],
    );
  }
}

class ApiFailure implements Exception {
  const ApiFailure(this.message, {this.statusCode, this.unavailable = false});

  final String message;
  final int? statusCode;
  final bool unavailable;

  bool get missingEndpoint => statusCode == 404 || statusCode == 501;

  @override
  String toString() => message;
}

int _asInt(Object? value, {int fallback = 0}) {
  if (value is int) {
    return value;
  }
  if (value is num) {
    return value.toInt();
  }
  return int.tryParse(value?.toString() ?? '') ?? fallback;
}

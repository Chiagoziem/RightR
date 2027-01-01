import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/models.dart';
import '../services/api_client.dart';

class WorkspaceController extends ChangeNotifier {
  WorkspaceController({ApiClient? apiClient}) : api = apiClient ?? ApiClient();

  static const String baseUrlKey = 'rightr.api_base_url';

  final ApiClient api;

  HealthStatus health = HealthStatus.unavailable('Checking backend…');
  ProviderSettings provider = ProviderSettings.unconfigured();
  List<AdapterInfo> adapters = const [];
  List<Novel> novels = const [];
  List<Chapter> chapters = const [];
  List<StyleRule> styleRules = const [];
  String? selectedNovelId;
  String? selectedChapterId;
  String sceneTag = 'general';
  String notes = '';
  String bullets = '';
  String draftText = '';
  bool extractRules = true;
  bool loading = false;
  bool generating = false;
  bool approving = false;
  String? bannerError;
  String? actionError;

  Novel? get selectedNovel {
    for (final novel in novels) {
      if (novel.id == selectedNovelId) {
        return novel;
      }
    }
    return null;
  }

  Chapter? get selectedChapter {
    for (final chapter in chapters) {
      if (chapter.id == selectedChapterId) {
        return chapter;
      }
    }
    return null;
  }

  bool get libraryEmpty => novels.isEmpty;
  bool get providerConfigured => provider.isConfigured;
  bool get canGenerate =>
      health.isHealthy &&
      providerConfigured &&
      selectedNovelId != null &&
      bullets.trim().isNotEmpty &&
      !generating;

  String? get generateHint {
    if (!health.isHealthy) {
      return 'Start the backend and wait until GET /health is ok.';
    }
    if (!providerConfigured) {
      return 'Configure Gemini or Ollama in Settings before generating.';
    }
    if (selectedNovelId == null) {
      return 'Ingest a reference novel before generating a scene.';
    }
    if (bullets.trim().isEmpty) {
      return 'Add at least one bullet point for the scene.';
    }
    return null;
  }

  Future<void> bootstrap() async {
    final prefs = await SharedPreferences.getInstance();
    final stored = prefs.getString(baseUrlKey);
    if (stored != null && stored.trim().isNotEmpty) {
      api.updateBaseUrl(stored);
    }
    await refreshAll();
  }

  Future<void> setBaseUrl(String baseUrl) async {
    api.updateBaseUrl(baseUrl);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(baseUrlKey, api.baseUrl);
    await refreshAll();
  }

  Future<void> refreshAll() async {
    loading = true;
    bannerError = null;
    notifyListeners();
    try {
      health = await api.getHealth();
      try {
        provider = await api.getProviderSettings();
      } on ApiFailure catch (error) {
        provider = ProviderSettings.unconfigured();
        bannerError = error.message;
      }
      try {
        adapters = await api.listAdapters();
      } on ApiFailure catch (error) {
        adapters = const [];
        bannerError ??= error.message;
      }
      try {
        novels = await api.listNovels();
      } on ApiFailure catch (error) {
        novels = const [];
        bannerError ??= error.message;
      }
      if (selectedNovelId != null &&
          novels.every((novel) => novel.id != selectedNovelId)) {
        selectedNovelId = null;
        selectedChapterId = null;
      }
      selectedNovelId ??= novels.isEmpty ? null : novels.first.id;
      await _loadNovelDetails();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> selectNovel(String? novelId) async {
    selectedNovelId = novelId;
    selectedChapterId = null;
    draftText = '';
    await _loadNovelDetails();
    notifyListeners();
  }

  Future<void> selectChapter(String? chapterId) async {
    selectedChapterId = chapterId;
    final chapter = selectedChapter;
    if (chapter != null) {
      draftText = chapter.editorText;
    }
    notifyListeners();
  }

  void setSceneTag(String value) {
    sceneTag = value;
    notifyListeners();
  }

  void setNotes(String value) {
    notes = value;
  }

  void setBullets(String value) {
    bullets = value;
    notifyListeners();
  }

  void setDraftText(String value) {
    draftText = value;
  }

  void setExtractRules(bool value) {
    extractRules = value;
    notifyListeners();
  }

  Future<void> generateScene() async {
    final hint = generateHint;
    if (hint != null || selectedNovelId == null) {
      actionError = hint ?? 'Select a novel first.';
      notifyListeners();
      return;
    }
    generating = true;
    actionError = null;
    notifyListeners();
    try {
      final points = bullets
          .split('\n')
          .map((line) => line.replaceFirst(RegExp(r'^[-*]\s*'), '').trim())
          .where((line) => line.isNotEmpty)
          .toList();
      final result = await api.generateScene(
        novelId: selectedNovelId!,
        bulletPoints: points,
        chapterId: selectedChapterId,
        sceneTag: sceneTag,
        notes: notes,
      );
      draftText = result.rawDraft;
      selectedChapterId = result.chapterId;
      await _loadNovelDetails();
      final chapter = await api.getChapter(result.chapterId);
      if (chapter != null) {
        draftText = chapter.editorText.isEmpty ? result.rawDraft : chapter.editorText;
      }
    } on ApiFailure catch (error) {
      actionError = error.message;
    } finally {
      generating = false;
      notifyListeners();
    }
  }

  Future<void> approveChapter() async {
    if (selectedChapterId == null) {
      actionError = 'Generate or select a chapter before approving.';
      notifyListeners();
      return;
    }
    if (draftText.trim().isEmpty) {
      actionError = 'The draft is empty.';
      notifyListeners();
      return;
    }
    approving = true;
    actionError = null;
    notifyListeners();
    try {
      await api.approveChapter(
        chapterId: selectedChapterId!,
        finalText: draftText,
        title: selectedChapter?.title,
        extractRules: extractRules,
      );
      await _loadNovelDetails();
    } on ApiFailure catch (error) {
      actionError = error.message;
    } finally {
      approving = false;
      notifyListeners();
    }
  }

  Future<void> disableRule(String ruleId) async {
    try {
      await api.disableStyleRule(ruleId);
      if (selectedNovelId != null) {
        styleRules = await api.listStyleRules(selectedNovelId!);
      }
    } on ApiFailure catch (error) {
      actionError = error.message;
    }
    notifyListeners();
  }

  Future<void> deleteRule(String ruleId) async {
    if (selectedNovelId == null) {
      return;
    }
    try {
      await api.deleteStyleRule(novelId: selectedNovelId!, ruleId: ruleId);
      styleRules = await api.listStyleRules(selectedNovelId!);
    } on ApiFailure catch (error) {
      actionError = error.message;
    }
    notifyListeners();
  }

  Future<void> afterIngest(IngestResult result) async {
    selectedNovelId = result.novelId;
    selectedChapterId = null;
    await refreshAll();
  }

  Future<void> _loadNovelDetails() async {
    if (selectedNovelId == null) {
      chapters = const [];
      styleRules = const [];
      return;
    }
    try {
      chapters = await api.listChapters(selectedNovelId!);
    } on ApiFailure catch (error) {
      chapters = const [];
      actionError = error.message;
    }
    try {
      styleRules = await api.listStyleRules(selectedNovelId!);
    } on ApiFailure catch (error) {
      styleRules = const [];
      actionError ??= error.message;
    }
    if (selectedChapterId != null) {
      final chapter = selectedChapter;
      if (chapter != null && draftText.trim().isEmpty) {
        draftText = chapter.editorText;
      }
    }
  }
}

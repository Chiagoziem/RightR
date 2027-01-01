import 'package:flutter_test/flutter_test.dart';
import 'package:rightr/models/models.dart';

void main() {
  test('parses health, adapters, novels, and provider settings', () {
    final health = HealthStatus.fromJson({
      'status': 'ok',
      'postgres': true,
      'pgvector': true,
    });
    expect(health.isHealthy, isTrue);

    final adapter = AdapterInfo.fromJson({
      'adapter_key': 'example_site',
      'label': 'Example HTML novel site',
      'selectors': {
        'chapter_list': 'ul.chapter-list a',
        'chapter_content': '#chapter-content',
      },
    });
    expect(adapter.adapterKey, 'example_site');
    expect(adapter.selectors['chapter_content'], '#chapter-content');

    final novel = Novel.fromJson({
      'id': 'novel-1',
      'title': 'Sample Novel',
      'source_url': 'https://example.com/novel',
      'adapter_key': 'example_site',
      'chapter_count': 3,
    });
    expect(novel.chapterCount, 3);

    final settings = ProviderSettings.fromJson({
      'active_provider': 'gemini',
      'gemini_model': 'gemini-2.0-flash',
      'ollama_model': 'qwen3:4b',
      'ollama_base_url': 'http://localhost:11434',
      'has_gemini_key': false,
    });
    expect(settings.isConfigured, isFalse);
    expect(settings.pillLabel, 'Unconfigured');
  });

  test('ingest request includes optional selector override', () {
    const request = IngestRequest(
      adapterKey: 'example_site',
      novelUrl: 'https://example.com/novel',
      title: 'Sample Novel',
      chapterLimit: 10,
      selectorOverride: {'chapter_content': 'article'},
    );
    expect(request.toJson()['selector_override'], {'chapter_content': 'article'});
  });
}

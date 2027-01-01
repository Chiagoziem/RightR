import 'dart:convert';

import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../services/api_client.dart';

Future<IngestResult?> showIngestDialog({
  required BuildContext context,
  required ApiClient api,
}) {
  return showDialog<IngestResult>(
    context: context,
    barrierDismissible: false,
    builder: (context) => IngestDialog(api: api),
  );
}

class IngestDialog extends StatefulWidget {
  const IngestDialog({super.key, required this.api});

  final ApiClient api;

  @override
  State<IngestDialog> createState() => _IngestDialogState();
}

class _IngestDialogState extends State<IngestDialog> {
  final _urlController = TextEditingController();
  final _titleController = TextEditingController();
  final _limitController = TextEditingController(text: '10');
  final _overrideController = TextEditingController();

  List<AdapterInfo> _adapters = const [];
  String? _adapterKey;
  bool _loading = true;
  bool _submitting = false;
  String? _error;
  IngestResult? _result;

  AdapterInfo? get _selectedAdapter {
    for (final adapter in _adapters) {
      if (adapter.adapterKey == _adapterKey) {
        return adapter;
      }
    }
    return null;
  }

  @override
  void initState() {
    super.initState();
    _loadAdapters();
  }

  @override
  void dispose() {
    _urlController.dispose();
    _titleController.dispose();
    _limitController.dispose();
    _overrideController.dispose();
    super.dispose();
  }

  Future<void> _loadAdapters() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final adapters = await widget.api.listAdapters();
      AdapterInfo? preferred;
      for (final adapter in adapters) {
        if (adapter.adapterKey == 'example_site') {
          preferred = adapter;
          break;
        }
      }
      preferred ??= adapters.isEmpty ? null : adapters.first;
      setState(() {
        _adapters = adapters;
        _adapterKey = preferred?.adapterKey;
        _overrideController.text = preferred == null
            ? ''
            : const JsonEncoder.withIndent('  ').convert(preferred.selectors);
        _loading = false;
      });
    } on ApiFailure catch (error) {
      setState(() {
        _loading = false;
        _error = error.message;
      });
    }
  }

  Future<void> _submit() async {
    final adapterKey = _adapterKey;
    final url = _urlController.text.trim();
    final title = _titleController.text.trim();
    if (adapterKey == null || adapterKey.isEmpty) {
      setState(() => _error = 'Choose a site adapter.');
      return;
    }
    if (url.isEmpty || title.isEmpty) {
      setState(() => _error = 'Novel URL and title are required.');
      return;
    }
    Map<String, String>? override;
    final rawOverride = _overrideController.text.trim();
    if (rawOverride.isNotEmpty) {
      try {
        final decoded = jsonDecode(rawOverride);
        if (decoded is! Map) {
          throw const FormatException('Selector override must be a JSON object.');
        }
        override = decoded.map(
          (key, value) => MapEntry(key.toString(), value.toString()),
        );
      } on FormatException catch (error) {
        setState(() => _error = error.message);
        return;
      }
    }
    final limitText = _limitController.text.trim();
    final limit = limitText.isEmpty ? null : int.tryParse(limitText);
    if (limitText.isNotEmpty && (limit == null || limit < 1)) {
      setState(() => _error = 'Chapter limit must be a positive number.');
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final result = await widget.api.runIngest(
        IngestRequest(
          adapterKey: adapterKey,
          novelUrl: url,
          title: title,
          chapterLimit: limit,
          selectorOverride: override,
        ),
      );
      if (!mounted) {
        return;
      }
      setState(() {
        _result = result;
        _submitting = false;
      });
    } on ApiFailure catch (error) {
      setState(() {
        _submitting = false;
        _error = error.message;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Ingest reference novel'),
      content: SizedBox(
        width: 520,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'Choose the site adapter and the novel URL used as a guiding sample.',
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue: _adapterKey,
                      decoration: const InputDecoration(labelText: 'Website adapter'),
                      items: _adapters
                          .map(
                            (adapter) => DropdownMenuItem(
                              value: adapter.adapterKey,
                              child: Text('${adapter.label} (${adapter.adapterKey})'),
                            ),
                          )
                          .toList(),
                      onChanged: _submitting
                          ? null
                          : (value) {
                              final adapter = _adapters
                                  .where((item) => item.adapterKey == value)
                                  .firstOrNull;
                              setState(() {
                                _adapterKey = value;
                                if (adapter != null) {
                                  _overrideController.text =
                                      const JsonEncoder.withIndent(
                                        '  ',
                                      ).convert(adapter.selectors);
                                }
                              });
                            },
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _urlController,
                      enabled: !_submitting,
                      decoration: const InputDecoration(
                        labelText: 'Novel URL',
                        hintText: 'https://example.com/novel/sample-novel',
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _titleController,
                      enabled: !_submitting,
                      decoration: const InputDecoration(labelText: 'Novel title'),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _limitController,
                      enabled: !_submitting,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Chapter limit',
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _overrideController,
                      enabled: !_submitting,
                      minLines: 5,
                      maxLines: 8,
                      decoration: const InputDecoration(
                        labelText: 'Selector override JSON',
                        alignLabelWithHint: true,
                      ),
                    ),
                    if (_selectedAdapter != null) ...[
                      const SizedBox(height: 8),
                      Text(
                        'Selectors are pre-filled from the registered ${_selectedAdapter!.adapterKey} adapter.',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                    if (_error != null) ...[
                      const SizedBox(height: 12),
                      Text(
                        _error!,
                        style: TextStyle(color: Theme.of(context).colorScheme.error),
                      ),
                    ],
                    if (_result != null) ...[
                      const SizedBox(height: 12),
                      Text(
                        'Ingested ${_result!.chaptersIngested} chapters, '
                        '${_result!.chunksInserted} chunks inserted, '
                        '${_result!.chunksSkipped} skipped.',
                      ),
                    ],
                  ],
                ),
              ),
      ),
      actions: [
        TextButton(
          onPressed: _submitting ? null : () => Navigator.of(context).pop(_result),
          child: Text(_result == null ? 'Cancel' : 'Close'),
        ),
        FilledButton(
          onPressed: _submitting || _loading ? null : _submit,
          child: _submitting
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Text('Run ingest'),
        ),
      ],
    );
  }
}

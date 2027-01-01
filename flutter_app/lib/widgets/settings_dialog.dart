import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../services/api_client.dart';
import '../theme/app_theme.dart';

Future<void> showSettingsDialog({
  required BuildContext context,
  required ApiClient api,
  required ThemeController themeController,
  required ProviderSettings settings,
  required Future<void> Function(String baseUrl) onBaseUrlChanged,
  required Future<void> Function() onSaved,
}) {
  return showDialog<void>(
    context: context,
    builder: (context) => SettingsDialog(
      api: api,
      themeController: themeController,
      settings: settings,
      onBaseUrlChanged: onBaseUrlChanged,
      onSaved: onSaved,
    ),
  );
}

class SettingsDialog extends StatefulWidget {
  const SettingsDialog({
    super.key,
    required this.api,
    required this.themeController,
    required this.settings,
    required this.onBaseUrlChanged,
    required this.onSaved,
  });

  final ApiClient api;
  final ThemeController themeController;
  final ProviderSettings settings;
  final Future<void> Function(String baseUrl) onBaseUrlChanged;
  final Future<void> Function() onSaved;

  @override
  State<SettingsDialog> createState() => _SettingsDialogState();
}

class _SettingsDialogState extends State<SettingsDialog> {
  late final TextEditingController _baseUrlController;
  late final TextEditingController _geminiModelController;
  late final TextEditingController _ollamaModelController;
  late final TextEditingController _ollamaBaseUrlController;
  late String _provider;
  late AppThemePreference _themePreference;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _baseUrlController = TextEditingController(text: widget.api.baseUrl);
    _geminiModelController = TextEditingController(
      text: widget.settings.geminiModel,
    );
    _ollamaModelController = TextEditingController(
      text: widget.settings.ollamaModel.isEmpty
          ? 'qwen3:4b'
          : widget.settings.ollamaModel,
    );
    _ollamaBaseUrlController = TextEditingController(
      text: widget.settings.ollamaBaseUrl,
    );
    _provider = widget.settings.activeProvider;
    _themePreference = widget.themeController.preference;
  }

  @override
  void dispose() {
    _baseUrlController.dispose();
    _geminiModelController.dispose();
    _ollamaModelController.dispose();
    _ollamaBaseUrlController.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.onBaseUrlChanged(_baseUrlController.text);
      await widget.api.patchProviderSettings(
        activeProvider: _provider,
        geminiModel: _geminiModelController.text.trim(),
        ollamaModel: _ollamaModelController.text.trim().isEmpty
            ? 'qwen3:4b'
            : _ollamaModelController.text.trim(),
        ollamaBaseUrl: _ollamaBaseUrlController.text.trim(),
      );
      await widget.themeController.setPreference(_themePreference);
      await widget.onSaved();
      if (mounted) {
        Navigator.of(context).pop();
      }
    } on ApiFailure catch (error) {
      setState(() {
        _saving = false;
        _error = error.message;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Settings & provider'),
      content: SizedBox(
        width: 480,
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextField(
                controller: _baseUrlController,
                decoration: const InputDecoration(
                  labelText: 'API base URL',
                  hintText: 'http://127.0.0.1:8000',
                ),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _provider,
                decoration: const InputDecoration(labelText: 'Active provider'),
                items: const [
                  DropdownMenuItem(value: 'gemini', child: Text('Gemini')),
                  DropdownMenuItem(value: 'ollama', child: Text('Ollama')),
                ],
                onChanged: _saving
                    ? null
                    : (value) {
                        if (value != null) {
                          setState(() => _provider = value);
                        }
                      },
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _geminiModelController,
                decoration: const InputDecoration(labelText: 'Gemini model'),
              ),
              const SizedBox(height: 8),
              Text(
                widget.settings.hasGeminiKey
                    ? 'Gemini API key is set on the backend.'
                    : 'Gemini API key is not set. Add GEMINI_API_KEY to backend/.env and restart the API.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _ollamaModelController,
                decoration: const InputDecoration(
                  labelText: 'Ollama model',
                  hintText: 'qwen3:4b',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _ollamaBaseUrlController,
                decoration: const InputDecoration(
                  labelText: 'Ollama base URL',
                  hintText: 'http://localhost:11434',
                ),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<AppThemePreference>(
                initialValue: _themePreference,
                decoration: const InputDecoration(labelText: 'Theme mode'),
                items: const [
                  DropdownMenuItem(
                    value: AppThemePreference.system,
                    child: Text('System (default Light-biased)'),
                  ),
                  DropdownMenuItem(
                    value: AppThemePreference.light,
                    child: Text('Light'),
                  ),
                  DropdownMenuItem(
                    value: AppThemePreference.dark,
                    child: Text('Dark'),
                  ),
                ],
                onChanged: _saving
                    ? null
                    : (value) {
                        if (value != null) {
                          setState(() => _themePreference = value);
                        }
                      },
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                Text(
                  _error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ],
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Text('Save'),
        ),
      ],
    );
  }
}

import 'package:material_ui/material_ui.dart';

import '../state/workspace_controller.dart';
import '../theme/app_theme.dart';
import '../widgets/ingest_dialog.dart';
import '../widgets/settings_dialog.dart';

class WorkspaceScreen extends StatefulWidget {
  const WorkspaceScreen({
    super.key,
    required this.controller,
    required this.themeController,
  });

  final WorkspaceController controller;
  final ThemeController themeController;

  @override
  State<WorkspaceScreen> createState() => _WorkspaceScreenState();
}

class _WorkspaceScreenState extends State<WorkspaceScreen> {
  late final TextEditingController _notesController;
  late final TextEditingController _bulletsController;
  late final TextEditingController _draftController;

  WorkspaceController get controller => widget.controller;

  @override
  void initState() {
    super.initState();
    _notesController = TextEditingController(text: controller.notes);
    _bulletsController = TextEditingController(text: controller.bullets);
    _draftController = TextEditingController(text: controller.draftText);
    controller.addListener(_syncEditors);
    widget.themeController.addListener(_onThemeChanged);
  }

  @override
  void dispose() {
    controller.removeListener(_syncEditors);
    widget.themeController.removeListener(_onThemeChanged);
    _notesController.dispose();
    _bulletsController.dispose();
    _draftController.dispose();
    super.dispose();
  }

  void _onThemeChanged() {
    if (mounted) {
      setState(() {});
    }
  }

  void _syncEditors() {
    if (_draftController.text != controller.draftText) {
      _draftController.text = controller.draftText;
    }
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _openIngest() async {
    final result = await showIngestDialog(context: context, api: controller.api);
    if (result != null) {
      await controller.afterIngest(result);
    }
  }

  Future<void> _openSettings() async {
    await showSettingsDialog(
      context: context,
      api: controller.api,
      themeController: widget.themeController,
      settings: controller.provider,
      onBaseUrlChanged: controller.setBaseUrl,
      onSaved: controller.refreshAll,
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final gradient =
        theme.extension<BrandGradientExtension>() ?? BrandGradientExtension.brand;

    return Scaffold(
      body: Column(
        children: [
          _TopBar(
            controller: controller,
            themeController: widget.themeController,
            gradient: gradient.accent,
            onIngest: _openIngest,
            onSettings: _openSettings,
          ),
          if (controller.loading) const LinearProgressIndicator(minHeight: 2),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  _StatusBanners(
                    controller: controller,
                    onIngest: _openIngest,
                    onSettings: _openSettings,
                  ),
                  if (controller.actionError != null)
                    _Banner(
                      color: theme.colorScheme.errorContainer,
                      child: Text(controller.actionError!),
                    ),
                  const SizedBox(height: 12),
                  Expanded(
                    child: LayoutBuilder(
                      builder: (context, constraints) {
                        final stacked = constraints.maxWidth < 980;
                        final left = _LeftPane(
                          controller: controller,
                          notesController: _notesController,
                          bulletsController: _bulletsController,
                        );
                        final right = _RightPane(
                          controller: controller,
                          draftController: _draftController,
                        );
                        if (stacked) {
                          return ListView(
                            children: [
                              SizedBox(height: 640, child: left),
                              const SizedBox(height: 12),
                              SizedBox(height: 640, child: right),
                            ],
                          );
                        }
                        return Row(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Expanded(flex: 5, child: left),
                            const SizedBox(width: 12),
                            Expanded(flex: 6, child: right),
                          ],
                        );
                      },
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({
    required this.controller,
    required this.themeController,
    required this.gradient,
    required this.onIngest,
    required this.onSettings,
  });

  final WorkspaceController controller;
  final ThemeController themeController;
  final LinearGradient gradient;
  final VoidCallback onIngest;
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Material(
      color: theme.colorScheme.surface,
      child: Container(
        decoration: BoxDecoration(
          border: Border(bottom: BorderSide(color: theme.dividerColor)),
        ),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        child: Wrap(
          spacing: 10,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Image.asset(
                'assets/ofuani_logo.png',
                width: 36,
                height: 36,
                errorBuilder: (_, _, _) => Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    gradient: gradient,
                    borderRadius: BorderRadius.circular(8),
                  ),
                ),
              ),
            ),
            ShaderMask(
              shaderCallback: (bounds) => gradient.createShader(bounds),
              child: const Text(
                'RightR',
                style: TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w700,
                  color: Colors.white,
                ),
              ),
            ),
            _StatusPill(
              label: controller.health.isHealthy ? 'Backend healthy' : 'Backend down',
              ok: controller.health.isHealthy,
            ),
            SizedBox(
              width: 220,
              child: DropdownButtonFormField<String>(
                key: ValueKey('novel-${controller.selectedNovelId}-${controller.novels.length}'),
                initialValue: controller.selectedNovelId,
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'Novel',
                  isDense: true,
                ),
                items: controller.novels
                    .map(
                      (novel) => DropdownMenuItem(
                        value: novel.id,
                        child: Text(novel.title, overflow: TextOverflow.ellipsis),
                      ),
                    )
                    .toList(),
                onChanged: controller.novels.isEmpty
                    ? null
                    : (value) => controller.selectNovel(value),
              ),
            ),
            SizedBox(
              width: 200,
              child: DropdownButtonFormField<String>(
                key: ValueKey(
                  'chapter-${controller.selectedChapterId}-${controller.chapters.length}',
                ),
                initialValue: controller.selectedChapterId,
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'Chapter',
                  isDense: true,
                ),
                items: controller.chapters
                    .map(
                      (chapter) => DropdownMenuItem(
                        value: chapter.id,
                        child: Text(
                          chapter.displayTitle,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    )
                    .toList(),
                onChanged: controller.chapters.isEmpty
                    ? null
                    : (value) => controller.selectChapter(value),
              ),
            ),
            _StatusPill(
              label: controller.provider.pillLabel,
              ok: controller.providerConfigured,
            ),
            FilledButton.icon(
              onPressed: onIngest,
              icon: const Icon(Icons.cloud_download_outlined),
              label: const Text('Ingest Novel'),
            ),
            IconButton(
              tooltip: 'Theme: ${themeController.preference.name}',
              onPressed: themeController.cyclePreference,
              icon: Icon(switch (themeController.preference) {
                AppThemePreference.system => Icons.brightness_auto_outlined,
                AppThemePreference.light => Icons.light_mode_outlined,
                AppThemePreference.dark => Icons.dark_mode_outlined,
              }),
            ),
            OutlinedButton.icon(
              onPressed: onSettings,
              icon: const Icon(Icons.settings_outlined),
              label: const Text('Settings'),
            ),
          ],
        ),
      ),
    );
  }
}

class _StatusBanners extends StatelessWidget {
  const _StatusBanners({
    required this.controller,
    required this.onIngest,
    required this.onSettings,
  });

  final WorkspaceController controller;
  final VoidCallback onIngest;
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) {
    final banners = <Widget>[];
    if (!controller.health.isHealthy) {
      banners.add(
        _Banner(
          color: Theme.of(context).colorScheme.errorContainer,
          child: Text(
            controller.health.detail ??
                'Backend health check failed. Confirm the API is running at ${controller.api.baseUrl}.',
          ),
        ),
      );
    }
    if (controller.libraryEmpty) {
      banners.add(
        _Banner(
          color: Theme.of(context).colorScheme.secondaryContainer,
          child: Row(
            children: [
              const Expanded(
                child: Text(
                  'No reference novels are ingested yet. Add a guiding sample to train scene retrieval.',
                ),
              ),
              TextButton(
                onPressed: onIngest,
                child: const Text('Open Ingest'),
              ),
            ],
          ),
        ),
      );
    }
    if (!controller.providerConfigured) {
      banners.add(
        _Banner(
          color: Theme.of(context).colorScheme.tertiaryContainer,
          child: Row(
            children: [
              const Expanded(
                child: Text(
                  'No LLM provider is configured. Gemini needs GEMINI_API_KEY, or switch to a running Ollama qwen3:4b model.',
                ),
              ),
              TextButton(
                onPressed: onSettings,
                child: const Text('Open Settings'),
              ),
            ],
          ),
        ),
      );
    }
    if (controller.bannerError != null) {
      banners.add(
        _Banner(
          color: Theme.of(context).colorScheme.errorContainer,
          child: Text(controller.bannerError!),
        ),
      );
    }
    if (banners.isEmpty) {
      return const SizedBox.shrink();
    }
    return Column(
      children: [
        for (final banner in banners) ...[banner, const SizedBox(height: 8)],
      ],
    );
  }
}

class _LeftPane extends StatelessWidget {
  const _LeftPane({
    required this.controller,
    required this.notesController,
    required this.bulletsController,
  });

  final WorkspaceController controller;
  final TextEditingController notesController;
  final TextEditingController bulletsController;

  @override
  Widget build(BuildContext context) {
    final adapter = controller.adapters.isEmpty ? null : controller.adapters.first;
    return _Pane(
      title: 'Reference & Outline',
      child: ListView(
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Reference library',
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    controller.novels.isEmpty
                        ? 'No novels ingested.'
                        : '${controller.novels.length} novel(s): ${controller.novels.map((novel) => novel.title).join(', ')}',
                  ),
                  const SizedBox(height: 6),
                  Text(
                    adapter == null
                        ? 'No site adapters registered.'
                        : 'Adapter ${adapter.adapterKey}: ${adapter.label}',
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: controller.sceneTag,
            decoration: const InputDecoration(labelText: 'Scene tag'),
            items: const [
              DropdownMenuItem(value: 'general', child: Text('general')),
              DropdownMenuItem(value: 'dialogue', child: Text('dialogue')),
              DropdownMenuItem(value: 'action', child: Text('action')),
              DropdownMenuItem(value: 'lore', child: Text('lore')),
            ],
            onChanged: (value) {
              if (value != null) {
                controller.setSceneTag(value);
              }
            },
          ),
          const SizedBox(height: 12),
          TextField(
            controller: notesController,
            minLines: 2,
            maxLines: 4,
            onChanged: controller.setNotes,
            decoration: const InputDecoration(
              labelText: 'Continuity notes',
              alignLabelWithHint: true,
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: bulletsController,
            minLines: 6,
            maxLines: 10,
            onChanged: controller.setBullets,
            decoration: const InputDecoration(
              labelText: 'Scene bullets',
              hintText: 'One beat per line',
              alignLabelWithHint: true,
            ),
          ),
          const SizedBox(height: 12),
          Tooltip(
            message: controller.generateHint ?? 'Generate a scene draft',
            child: FilledButton.icon(
              onPressed: controller.canGenerate ? controller.generateScene : null,
              icon: controller.generating
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.auto_awesome),
              label: const Text('Generate Scene'),
            ),
          ),
          if (controller.generateHint != null) ...[
            const SizedBox(height: 8),
            Text(
              controller.generateHint!,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }
}

class _RightPane extends StatelessWidget {
  const _RightPane({
    required this.controller,
    required this.draftController,
  });

  final WorkspaceController controller;
  final TextEditingController draftController;

  @override
  Widget build(BuildContext context) {
    return _Pane(
      title: 'Draft Editor & Canon Loop',
      child: Column(
        children: [
          Expanded(
            child: TextField(
              controller: draftController,
              onChanged: controller.setDraftText,
              expands: true,
              maxLines: null,
              minLines: null,
              textAlignVertical: TextAlignVertical.top,
              decoration: const InputDecoration(
                hintText: 'Generated or edited chapter text appears here.',
                alignLabelWithHint: true,
              ),
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              FilterChip(
                label: const Text('Extract style rules'),
                selected: controller.extractRules,
                onSelected: controller.setExtractRules,
              ),
              const Spacer(),
              FilledButton.icon(
                onPressed: controller.approving ? null : controller.approveChapter,
                icon: const Icon(Icons.task_alt),
                label: const Text('Approve & Learn'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Align(
            alignment: Alignment.centerLeft,
            child: Text(
              'Style rules',
              style: Theme.of(context).textTheme.titleSmall,
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            height: 160,
            child: controller.styleRules.isEmpty
                ? const Align(
                    alignment: Alignment.centerLeft,
                    child: Text('No style rules yet.'),
                  )
                : ListView.builder(
                    itemCount: controller.styleRules.length,
                    itemBuilder: (context, index) {
                      final rule = controller.styleRules[index];
                      return ListTile(
                        dense: true,
                        title: Text(rule.ruleText),
                        subtitle: Text(rule.active ? 'Active' : 'Disabled'),
                        trailing: Wrap(
                          children: [
                            IconButton(
                              tooltip: 'Disable rule',
                              onPressed: rule.active
                                  ? () => controller.disableRule(rule.id)
                                  : null,
                              icon: const Icon(Icons.visibility_off_outlined),
                            ),
                            IconButton(
                              tooltip: 'Delete rule',
                              onPressed: () => controller.deleteRule(rule.id),
                              icon: const Icon(Icons.delete_outline),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

class _Pane extends StatelessWidget {
  const _Pane({required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: theme.cardColor,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.dividerColor),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(title, style: theme.textTheme.titleMedium),
            const SizedBox(height: 12),
            Expanded(child: child),
          ],
        ),
      ),
    );
  }
}

class _Banner extends StatelessWidget {
  const _Banner({required this.color, required this.child});

  final Color color;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(12),
      ),
      child: child,
    );
  }
}

class _StatusPill extends StatelessWidget {
  const _StatusPill({required this.label, required this.ok});

  final String label;
  final bool ok;

  @override
  Widget build(BuildContext context) {
    final color = ok ? BrandColors.forest : Theme.of(context).colorScheme.error;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color),
      ),
      child: Text(label, style: TextStyle(color: color, fontWeight: FontWeight.w600)),
    );
  }
}

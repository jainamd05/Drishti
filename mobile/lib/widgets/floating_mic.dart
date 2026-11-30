import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../app_state.dart';
import '../services/device.dart';
import '../theme.dart';
import '../voice_controller.dart';
import 'orb.dart';

/// Single floating orb above every screen, plus the voice sheet it opens.
class AssistantOverlay extends StatefulWidget {
  final GlobalKey<NavigatorState> navigatorKey;
  final Widget child;
  const AssistantOverlay({super.key, required this.navigatorKey, required this.child});

  @override
  State<AssistantOverlay> createState() => _AssistantOverlayState();
}

class _AssistantOverlayState extends State<AssistantOverlay> with WidgetsBindingObserver {
  Offset? _pos;
  bool _dragging = false;
  bool _open = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    Device.onVoiceRequested(_checkVoiceRequest);
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final app = context.read<AppState>();
      if (app.systemBubble && await Device.canOverlay()) await Device.startBubble();
      await _checkVoiceRequest();
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused) context.read<VoiceController>().pause();
    if (state == AppLifecycleState.resumed) {
      context.read<AppState>().refresh();
      _checkVoiceRequest();
    }
  }

  Future<void> _checkVoiceRequest() async {
    if (await Device.consumeVoiceRequest() && mounted) _openSheet();
  }

  Future<void> _openSheet() async {
    final navContext = widget.navigatorKey.currentContext;
    if (_open || navContext == null || context.read<AppState>().api == null) return;
    final voice = context.read<VoiceController>();
    setState(() => _open = true);
    voice.open();
    await showModalBottomSheet(
      context: navContext,
      backgroundColor: Colors.transparent,
      isScrollControlled: true,
      builder: (_) => const VoiceSheet(),
    );
    await voice.close();
    if (mounted) setState(() => _open = false);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const side = 68.0;
    final size = MediaQuery.sizeOf(context);
    final ready = context.select<AppState, bool>((a) => a.onboardingDone && a.api != null);
    final pos = _pos ?? Offset(size.width - side - 6, size.height * 0.68);

    return Stack(
      children: [
        widget.child,
        if (ready && !_open)
          AnimatedPositioned(
            duration: Duration(milliseconds: _dragging ? 0 : 250),
            curve: Curves.easeOutBack,
            left: pos.dx,
            top: pos.dy,
            child: GestureDetector(
              onTap: _openSheet,
              onPanStart: (_) => setState(() => _dragging = true),
              onPanUpdate: (d) => setState(() {
                final p = (_pos ?? pos) + d.delta;
                _pos = Offset(p.dx.clamp(0.0, size.width - side), p.dy.clamp(40.0, size.height - side - 24));
              }),
              onPanEnd: (_) => setState(() {
                _dragging = false;
                final p = _pos ?? pos;
                _pos = Offset(p.dx + side / 2 < size.width / 2 ? 6 : size.width - side - 6, p.dy);
              }),
              child: const Orb(size: side),
            ),
          ),
      ],
    );
  }
}

class VoiceSheet extends StatefulWidget {
  const VoiceSheet({super.key});

  @override
  State<VoiceSheet> createState() => _VoiceSheetState();
}

class _VoiceSheetState extends State<VoiceSheet> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _submit(VoiceController voice) {
    if (_text.text.trim().isEmpty) return;
    voice.send(_text.text);
    _text.clear();
  }

  @override
  Widget build(BuildContext context) {
    final voice = context.watch<VoiceController>();
    final contacts = context.watch<AppState>().data.contacts.where((c) => c.phone != null).take(8).toList();
    final media = MediaQuery.of(context);

    final status = voice.connecting
        ? 'जुड़ रहा हूं...'
        : voice.listening
            ? 'सुन रहा हूं...'
            : voice.thinking
                ? 'सोच रहा हूं...'
                : voice.speaking
                    ? (voice.isLive ? 'बोल रहा हूं... रोकने के लिए गोला दबाएं' : 'बोल रहा हूं...')
                    : 'गोले को दबाएं और बोलें';

    return Container(
      constraints: BoxConstraints(maxHeight: media.size.height * 0.85),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [Color(0xFF1C2B52), Color(0xFF0B1426)],
        ),
        borderRadius: BorderRadius.vertical(top: Radius.circular(32)),
      ),
      padding: EdgeInsets.fromLTRB(20, 12, 20, media.viewInsets.bottom + media.padding.bottom + 16),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(width: 40, height: 4,
                decoration: BoxDecoration(color: Colors.white24, borderRadius: BorderRadius.circular(2))),
            const SizedBox(height: 12),
            GestureDetector(
              onTap: voice.toggleMic,
              child: Orb(size: 130, listening: voice.listening, busy: voice.thinking || voice.connecting),
            ),
            Text(status, style: const TextStyle(color: AppColors.textSecondary)),
            if (voice.transcript.isNotEmpty) _Bubble(text: voice.transcript, isUser: true),
            if (voice.reply.isNotEmpty) _Bubble(text: voice.reply, isUser: false),
            for (final p in voice.pending)
              Card(
                margin: const EdgeInsets.only(top: 12),
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    children: [
                      Text(p.summary, textAlign: TextAlign.center, style: const TextStyle(fontSize: 17)),
                      const SizedBox(height: 10),
                      Row(children: [
                        Expanded(child: OutlinedButton(onPressed: () => voice.reject(p), child: const Text('नहीं'))),
                        const SizedBox(width: 10),
                        Expanded(child: ElevatedButton(onPressed: () => voice.confirm(p), child: const Text('हां, करो'))),
                      ]),
                    ],
                  ),
                ),
              ),
            for (final link in voice.links)
              Padding(
                padding: const EdgeInsets.only(top: 12),
                child: SizedBox(
                  width: double.infinity,
                  child: ElevatedButton.icon(
                    icon: const Icon(Icons.open_in_new),
                    label: Text((link['label'] ?? 'Open').toString()),
                    onPressed: () => voice.openLink(link['url'].toString()),
                  ),
                ),
              ),
            const SizedBox(height: 16),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(children: [
                _quick(Icons.medication, 'दवाई याद दिलाओ', () => voice.send('मुझे दवाई का रिमाइंडर लगाना है')),
                _quick(Icons.alarm, 'अलार्म', () => voice.send('मुझे अलार्म लगाना है')),
                _quick(Icons.note_add, 'नोट लिखो', () => voice.send('मुझे एक नोट लिखना है')),
                _quick(Icons.today, 'आज क्या है', () => voice.send('आज मेरे क्या काम और रिमाइंडर हैं?')),
                for (final c in contacts)
                  _quick(Icons.call, c.name, () => voice.openLink('tel:${c.phone!.replaceAll(RegExp(r'[^0-9+]'), '')}')),
              ]),
            ),
            const SizedBox(height: 12),
            Row(children: [
              Expanded(
                child: TextField(
                  controller: _text,
                  decoration: const InputDecoration(hintText: 'यहां लिखें...', isDense: true),
                  onSubmitted: (_) => _submit(voice),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(onPressed: () => _submit(voice), icon: const Icon(Icons.send)),
            ]),
            // A live session keeps listening by itself.
            if (!voice.isLive) SwitchListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              title: const Text('जवाब के बाद फिर सुनो', style: TextStyle(color: AppColors.textSecondary)),
              value: voice.autoListen,
              onChanged: voice.setAutoListen,
            ),
          ],
        ),
      ),
    );
  }

  Widget _quick(IconData icon, String label, VoidCallback onTap) => Padding(
    padding: const EdgeInsets.only(right: 8),
    child: ActionChip(
      avatar: Icon(icon, size: 18, color: AppColors.accentLight),
      label: Text(label),
      backgroundColor: AppColors.card,
      shape: const StadiumBorder(),
      onPressed: onTap,
    ),
  );
}

class _Bubble extends StatelessWidget {
  final String text;
  final bool isUser;
  const _Bubble({required this.text, required this.isUser});

  @override
  Widget build(BuildContext context) => Align(
    alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
    child: Container(
      margin: const EdgeInsets.only(top: 12),
      constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.78),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: isUser ? AppColors.accent.withValues(alpha: 0.25) : Colors.white.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Text(text, style: const TextStyle(fontSize: 16, color: AppColors.textPrimary)),
    ),
  );
}

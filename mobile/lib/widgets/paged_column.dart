import 'package:material_ui/material_ui.dart';

/// Pages the visible list without discarding the complete reminder sync dataset.
/// The full dataset is still required to schedule alarms and compute summaries.
class PagedColumn extends StatefulWidget {
  static const pageSize = 20;
  final int count;
  final IndexedWidgetBuilder itemBuilder;

  const PagedColumn({
    super.key,
    required this.count,
    required this.itemBuilder,
  });

  @override
  State<PagedColumn> createState() => _PagedColumnState();
}

class _PagedColumnState extends State<PagedColumn> {
  int _page = 0;

  @override
  void didUpdateWidget(covariant PagedColumn oldWidget) {
    super.didUpdateWidget(oldWidget);
    final pages = (widget.count + PagedColumn.pageSize - 1) ~/
        PagedColumn.pageSize;
    if (_page >= pages) _page = pages == 0 ? 0 : pages - 1;
  }

  @override
  Widget build(BuildContext context) {
    if (widget.count == 0) return const SizedBox.shrink();
    final pages = (widget.count + PagedColumn.pageSize - 1) ~/
        PagedColumn.pageSize;
    final start = _page * PagedColumn.pageSize;
    final end = (start + PagedColumn.pageSize).clamp(0, widget.count).toInt();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var i = start; i < end; i++) widget.itemBuilder(context, i),
        if (pages > 1)
          Center(
            child: Wrap(
              alignment: WrapAlignment.center,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8,
              children: [
                OutlinedButton(
                  onPressed: _page > 0 ? () => setState(() => _page--) : null,
                  child: const Text('Previous'),
                ),
                Text('Page ${_page + 1} of $pages'),
                OutlinedButton(
                  onPressed: _page + 1 < pages
                      ? () => setState(() => _page++)
                      : null,
                  child: const Text('Next'),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

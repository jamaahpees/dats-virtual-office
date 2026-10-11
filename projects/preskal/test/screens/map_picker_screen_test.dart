import 'package:aplikasiabsensi/screens/map_picker_screen.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  testWidgets('add favorite requires a non-empty name', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: MapPickerScreen(
          args: MapPickerArgs(
            initialLat: 3.3254742475410577,
            initialLng: 117.58197895898047,
            initialRadius: 200,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Add Favorite'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), '   ');
    await tester.tap(find.text('Simpan'));
    await tester.pump();

    expect(find.text('Nama favorite wajib diisi.'), findsOneWidget);
  });

  testWidgets('map picker renders north reset and Tarakan controls', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: MapPickerScreen(
          args: MapPickerArgs(
            initialLat: 3.3,
            initialLng: 117.5,
            initialRadius: 200,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.byTooltip('Back Oriented to North'), findsOneWidget);
    expect(find.byTooltip('Kembali ke titik default Tarakan'), findsOneWidget);
  });

  testWidgets('invalid initial coordinates fall back to Tarakan default', (
    tester,
  ) async {
    MapPickerResult? picked;

    await tester.pumpWidget(
      MaterialApp(
        home: _MapPickerHost(
          args: const MapPickerArgs(
            initialLat: 999,
            initialLng: -999,
            initialRadius: 200,
          ),
          onPicked: (result) => picked = result,
        ),
      ),
    );

    await tester.tap(find.byKey(const ValueKey('open-map-picker')));
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Gunakan Titik Ini'));
    await tester.pumpAndSettle();

    expect(picked, isNotNull);
    expect(picked!.latitude, closeTo(kDefaultMapLatTarakan, 1e-9));
    expect(picked!.longitude, closeTo(kDefaultMapLngTarakan, 1e-9));
  });

  testWidgets('specific distance menu supports radius above 5 km', (
    tester,
  ) async {
    MapPickerResult? picked;

    await tester.pumpWidget(
      MaterialApp(
        home: _MapPickerHost(
          args: const MapPickerArgs(
            initialLat: kDefaultMapLatTarakan,
            initialLng: kDefaultMapLngTarakan,
            initialRadius: 200,
          ),
          onPicked: (result) => picked = result,
        ),
      ),
    );

    await tester.tap(find.byKey(const ValueKey('open-map-picker')));
    await tester.pumpAndSettle();

    expect(
      find.byKey(const ValueKey('specific-radius-button')),
      findsOneWidget,
    );

    await tester.tap(find.byKey(const ValueKey('specific-radius-button')));
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byKey(const ValueKey('specific-radius-input')),
      '7500',
    );
    await tester.tap(find.text('Gunakan Jarak Ini'));
    await tester.pumpAndSettle();

    expect(find.text('Spesifik: 7.5 km'), findsOneWidget);

    await tester.tap(find.byTooltip('Gunakan Titik Ini'));
    await tester.pumpAndSettle();

    expect(picked, isNotNull);
    expect(picked!.radiusMeters, 7500);
  });
}

class _MapPickerHost extends StatelessWidget {
  const _MapPickerHost({required this.args, required this.onPicked});

  final MapPickerArgs args;
  final ValueChanged<MapPickerResult?> onPicked;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: ElevatedButton(
          key: const ValueKey('open-map-picker'),
          onPressed: () async {
            final result = await Navigator.of(context).push<MapPickerResult>(
              MaterialPageRoute(builder: (_) => MapPickerScreen(args: args)),
            );
            onPicked(result);
          },
          child: const Text('Open'),
        ),
      ),
    );
  }
}

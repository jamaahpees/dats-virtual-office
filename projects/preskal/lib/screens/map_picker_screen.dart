import 'package:aplikasiabsensi/models/map_location_favorite.dart';
import 'package:aplikasiabsensi/models/map_tile_option.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:shared_preferences/shared_preferences.dart';

class MapPickerArgs {
  const MapPickerArgs({
    required this.initialLat,
    required this.initialLng,
    required this.initialRadius,
    this.isViewOnly = false,
  });

  final double initialLat;
  final double initialLng;
  final int initialRadius;
  final bool isViewOnly;
}

class MapPickerResult {
  const MapPickerResult({
    required this.latitude,
    required this.longitude,
    required this.radiusMeters,
    this.favorite,
  });

  final double latitude;
  final double longitude;
  final int radiusMeters;
  final MapLocationFavorite? favorite;
}

class MapPickerScreen extends StatefulWidget {
  const MapPickerScreen({required this.args, super.key});

  final MapPickerArgs args;

  @override
  State<MapPickerScreen> createState() => _MapPickerScreenState();
}

class _MapPickerScreenState extends State<MapPickerScreen> {
  static const List<MapTileOption> _tileOptions = [
    MapTileOption(
      label: 'Google CN Satellite',
      urlTemplate:
          'https://www.google.cn/maps/vt?lyrs=s@189&gl=cn&x={x}&y={y}&z={z}',
    ),
    MapTileOption(
      label: 'ArcGIS World Imagery',
      urlTemplate:
          'https://server.arcgisonline.com/ArcGis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    ),
    MapTileOption(
      label: 'OpenStreetMap',
      urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      userAgentPackageName: 'com.bwskalv.preskalv',
    ),
  ];

  final MapController _mapController = MapController();
  late LatLng _selected;
  late int _radiusMeters;
  int _selectedTileIndex = 0;
  double _rotation = 0;
  List<MapLocationFavorite> _favorites = const [];
  String? _activeFavoriteName;

  @override
  void initState() {
    super.initState();
    _selected = _validatedLatLng(
      widget.args.initialLat,
      widget.args.initialLng,
    );
    _radiusMeters = _validatedRadius(widget.args.initialRadius);
    _loadFavorites();
  }

  @override
  void dispose() {
    _mapController.dispose();
    super.dispose();
  }

  LatLng _validatedLatLng(double lat, double lng) {
    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
      return const LatLng(kDefaultMapLatTarakan, kDefaultMapLngTarakan);
    }
    return LatLng(lat, lng);
  }

  int _validatedRadius(int radius) {
    if (radius < kMinWorkRadiusMeters) return kMinWorkRadiusMeters;
    if (radius > kMaxWorkRadiusMeters) return kMaxWorkRadiusMeters;
    return radius;
  }

  String _radiusLabel(int radiusMeters) {
    if (radiusMeters >= 1000) {
      final inKm = radiusMeters / 1000;
      final formatted = inKm == inKm.roundToDouble()
          ? inKm.toStringAsFixed(0)
          : inKm.toStringAsFixed(1);
      return '$formatted km';
    }
    return '$radiusMeters m';
  }

  Future<void> _pickSpecificRadiusAboveFiveKm() async {
    final controller = TextEditingController(
      text: _radiusMeters > kSliderMaxWorkRadiusMeters
          ? _radiusMeters.toString()
          : (kSliderMaxWorkRadiusMeters + 1000).toString(),
    );

    final result = await showDialog<int>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Pilih Jarak Spesifik > 5 km'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TextField(
              key: const ValueKey('specific-radius-input'),
              controller: controller,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                labelText: 'Jarak spesifik (meter)',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              'Masukkan jarak antara ${kSliderMaxWorkRadiusMeters + 1} sampai $kMaxWorkRadiusMeters meter.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: () {
              final parsed = int.tryParse(controller.text.trim());
              if (parsed == null ||
                  parsed <= kSliderMaxWorkRadiusMeters ||
                  parsed > kMaxWorkRadiusMeters) {
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text(
                      'Jarak spesifik harus antara ${kSliderMaxWorkRadiusMeters + 1} dan $kMaxWorkRadiusMeters meter.',
                    ),
                  ),
                );
                return;
              }
              Navigator.of(context).pop(parsed);
            },
            child: const Text('Gunakan Jarak Ini'),
          ),
        ],
      ),
    );

    if (result == null) return;

    setState(() {
      _radiusMeters = _validatedRadius(result);
      _activeFavoriteName = null;
    });
  }

  Future<void> _loadFavorites() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(kPrefMapLocationFavorites);

    if (!mounted) return;
    setState(() => _favorites = MapLocationFavorite.listFromStorage(raw));
  }

  Future<void> _persistFavorites() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      kPrefMapLocationFavorites,
      MapLocationFavorite.listToStorage(_favorites),
    );
  }

  Future<void> _addFavoriteWithName() async {
    final nameController = TextEditingController(
      text: 'Favorit ${_favorites.length + 1}',
    );
    final rawName = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Add Favorite'),
        content: TextField(
          controller: nameController,
          autofocus: true,
          decoration: const InputDecoration(
            labelText: 'Nama Favorite',
            border: OutlineInputBorder(),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(nameController.text),
            child: const Text('Simpan'),
          ),
        ],
      ),
    );

    if (rawName == null) return;

    final validationError = MapLocationFavorite.validateName(rawName);
    if (validationError != null) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(validationError)));
      return;
    }

    final favorite = MapLocationFavorite.create(
      name: rawName,
      latitude: _selected.latitude,
      longitude: _selected.longitude,
      radiusMeters: _radiusMeters,
    );

    final duplicateIndex = _favorites.indexWhere(
      (item) => item.name.toLowerCase() == favorite.name.toLowerCase(),
    );

    if (duplicateIndex >= 0) {
      final updated = [..._favorites];
      updated[duplicateIndex] = favorite;
      setState(() {
        _favorites = updated;
        _activeFavoriteName = favorite.name;
      });
    } else {
      setState(() {
        _favorites = [..._favorites, favorite];
        _activeFavoriteName = favorite.name;
      });
    }

    await _persistFavorites();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Favorite "${favorite.name}" tersimpan.')),
    );
  }

  Future<void> _showFavoriteList() async {
    if (_favorites.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Belum ada favorite tersimpan.')),
      );
      return;
    }

    final selectedFavorite = await showModalBottomSheet<MapLocationFavorite>(
      context: context,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 4, 16, 8),
              child: Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'List Favorite',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
              ),
            ),
            Flexible(
              child: ListView.separated(
                shrinkWrap: true,
                itemCount: _favorites.length,
                separatorBuilder: (_, _) => const Divider(height: 1),
                itemBuilder: (context, index) {
                  final item = _favorites[index];
                  return ListTile(
                    leading: const Icon(Icons.star),
                    title: Text(item.name),
                    subtitle: Text(
                      '${item.latitude.toStringAsFixed(6)}, ${item.longitude.toStringAsFixed(6)} - ${item.radiusMeters} m',
                    ),
                    trailing: IconButton(
                      icon: const Icon(Icons.delete_outline),
                      tooltip: 'Hapus Favorite',
                      onPressed: () {
                        Navigator.of(context).pop();
                        _deleteFavorite(item);
                      },
                    ),
                    onTap: () => Navigator.of(context).pop(item),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );

    if (selectedFavorite == null || !mounted) return;
    _applyFavorite(selectedFavorite);
  }

  Future<void> _deleteFavorite(MapLocationFavorite favorite) async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Hapus Favorite'),
        content: Text('Hapus favorite "${favorite.name}"?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            child: const Text('Hapus'),
          ),
        ],
      ),
    );

    if (confirm != true) return;

    setState(() {
      _favorites = _favorites
          .where((item) => item.name != favorite.name)
          .toList();
      if (_activeFavoriteName == favorite.name) {
        _activeFavoriteName = null;
      }
    });
    await _persistFavorites();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Favorite "${favorite.name}" dihapus.')),
    );
  }

  void _applyFavorite(MapLocationFavorite favorite) {
    final target = LatLng(favorite.latitude, favorite.longitude);
    setState(() {
      _selected = target;
      _radiusMeters = _validatedRadius(favorite.radiusMeters);
      _activeFavoriteName = favorite.name;
    });
    _mapController.move(target, _safeCurrentZoom());
  }

  double _safeCurrentZoom() {
    try {
      return _mapController.camera.zoom;
    } catch (_) {
      return 17;
    }
  }

  void _resetOrientationToNorth() {
    _mapController.rotate(0);
  }

  void _goToTarakanDefault() {
    const target = LatLng(kDefaultMapLatTarakan, kDefaultMapLngTarakan);
    setState(() {
      _selected = target;
      _activeFavoriteName = null;
    });
    _mapController.move(target, _safeCurrentZoom());
  }

  @override
  Widget build(BuildContext context) {
    final tile = _tileOptions[_selectedTileIndex];

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.args.isViewOnly ? 'Lihat Posisi' : 'Pilih Titik Radius User'),
        actions: widget.args.isViewOnly ? [] : [
          IconButton(
            icon: const Icon(Icons.star_outline),
            tooltip: 'Add Favorite',
            onPressed: _addFavoriteWithName,
          ),
          IconButton(
            icon: const Icon(Icons.bookmarks_outlined),
            tooltip: 'List Favorite',
            onPressed: _showFavoriteList,
          ),
          IconButton(
            icon: const Icon(Icons.check),
            tooltip: 'Gunakan Titik Ini',
            onPressed: () {
              final favorite = _activeFavoriteName == null
                  ? null
                  : MapLocationFavorite.create(
                      name: _activeFavoriteName!,
                      latitude: _selected.latitude,
                      longitude: _selected.longitude,
                      radiusMeters: _radiusMeters,
                    );
              Navigator.of(context).pop(
                MapPickerResult(
                  latitude: _selected.latitude,
                  longitude: _selected.longitude,
                  radiusMeters: _radiusMeters,
                  favorite: favorite,
                ),
              );
            },
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              children: [
                DropdownButtonFormField<int>(
                  initialValue: _selectedTileIndex,
                  decoration: const InputDecoration(
                    labelText: 'Pilih Peta',
                    border: OutlineInputBorder(),
                  ),
                  items: List.generate(
                    _tileOptions.length,
                    (index) => DropdownMenuItem(
                      value: index,
                      child: Text(_tileOptions[index].label),
                    ),
                  ),
                  onChanged: (value) {
                    if (value == null) return;
                    setState(() => _selectedTileIndex = value);
                  },
                ),
                if (!widget.args.isViewOnly) ...[
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      const Text('Radius: '),
                      Expanded(
                        child: Slider(
                          value:
                              (_radiusMeters > kSliderMaxWorkRadiusMeters
                                      ? kSliderMaxWorkRadiusMeters
                                      : _radiusMeters)
                                  .toDouble(),
                          min: kMinWorkRadiusMeters.toDouble(),
                          max: kSliderMaxWorkRadiusMeters.toDouble(),
                          divisions:
                              (kSliderMaxWorkRadiusMeters -
                                  kMinWorkRadiusMeters) ~/
                              50,
                          label: _radiusMeters > kSliderMaxWorkRadiusMeters
                              ? '5 km+'
                              : _radiusLabel(_radiusMeters),
                          onChanged: (value) {
                            setState(() {
                              _radiusMeters = value.round();
                              _activeFavoriteName = null;
                            });
                          },
                        ),
                      ),
                      Text(_radiusLabel(_radiusMeters)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        OutlinedButton.icon(
                          key: const ValueKey('specific-radius-button'),
                          onPressed: _pickSpecificRadiusAboveFiveKm,
                          icon: const Icon(Icons.straighten),
                          label: const Text('Pilih Jarak > 5 km'),
                        ),
                        if (_radiusMeters > kSliderMaxWorkRadiusMeters)
                          Chip(
                            label: Text(
                              'Spesifik: ${_radiusLabel(_radiusMeters)}',
                            ),
                          ),
                      ],
                    ),
                  ),
                  Text(
                    'Titik: ${_selected.latitude.toStringAsFixed(6)}, ${_selected.longitude.toStringAsFixed(6)}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Tap peta untuk memilih titik kerja',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ],
            ),
          ),
          Expanded(
            child: Stack(
              children: [
                FlutterMap(
                  mapController: _mapController,
                  options: MapOptions(
                    initialCenter: _selected,
                    initialZoom: 17,
                    interactionOptions: InteractionOptions(
                      flags: widget.args.isViewOnly
                          ? InteractiveFlag.pinchZoom | InteractiveFlag.drag
                          : InteractiveFlag.all,
                    ),
                    onTap: widget.args.isViewOnly
                        ? null
                        : (_, latLng) {
                            setState(() {
                              _selected = latLng;
                              _activeFavoriteName = null;
                            });
                          },
                    onPositionChanged: (camera, _) {
                      final nextRotation = camera.rotation;
                      if ((nextRotation - _rotation).abs() > 0.1) {
                        setState(() => _rotation = nextRotation);
                      }
                    },
                  ),
                  children: [
                    TileLayer(
                      urlTemplate: tile.urlTemplate,
                      userAgentPackageName:
                          tile.userAgentPackageName ?? 'com.bwskalv.preskalv',
                    ),
                    CircleLayer(
                      circles: [
                        CircleMarker(
                          point: _selected,
                          radius: _radiusMeters.toDouble(),
                          useRadiusInMeter: true,
                          color: Colors.blue.withValues(alpha: 0.2),
                          borderColor: Colors.blue,
                          borderStrokeWidth: 2,
                        ),
                      ],
                    ),
                    MarkerLayer(
                      markers: [
                        Marker(
                          width: 42,
                          height: 42,
                          point: _selected,
                          child: const Icon(
                            Icons.location_pin,
                            size: 42,
                            color: Colors.red,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
                Positioned(
                  top: 12,
                  right: 12,
                  child: Column(
                    children: [
                      FloatingActionButton.small(
                        heroTag: 'north-orientation-btn',
                        tooltip: 'Back Oriented to North',
                        onPressed: _resetOrientationToNorth,
                        child: Transform.rotate(
                          angle: -_rotation * (3.1415926535897932 / 180),
                          child: const Icon(Icons.navigation),
                        ),
                      ),
                      const SizedBox(height: 8),
                      FloatingActionButton.small(
                        heroTag: 'tarakan-default-btn',
                        tooltip: 'Kembali ke titik default Tarakan',
                        onPressed: _goToTarakanDefault,
                        child: const Icon(Icons.my_location),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

import 'package:aplikasiabsensi/models/map_location_favorite.dart';
import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/models/user_work_location.dart';
import 'package:aplikasiabsensi/screens/map_picker_screen.dart';
import 'package:aplikasiabsensi/services/admin_user_service.dart';
import 'package:aplikasiabsensi/services/auth_service.dart';
import 'package:aplikasiabsensi/services/face_validation_settings_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

typedef AdminMapFavoriteLoader = Future<List<MapLocationFavorite>> Function();
typedef AdminMapPickerLauncher =
    Future<MapPickerResult?> Function(MapPickerArgs args);

class _BatchApplyFailure {
  const _BatchApplyFailure({required this.username, required this.reason});

  final String username;
  final String reason;
}

class _BatchApplyResult {
  const _BatchApplyResult({
    required this.totalTargets,
    required this.successCount,
    required this.failures,
  });

  final int totalTargets;
  final int successCount;
  final List<_BatchApplyFailure> failures;

  int get failureCount => failures.length;
}

class AdminUserManagementScreen extends StatefulWidget {
  const AdminUserManagementScreen({
    super.key,
    AdminUserService? service,
    AuthService? authService,
    FaceValidationSettingsService? faceValidationSettingsService,
    AdminMapFavoriteLoader? favoriteLoader,
    AdminMapPickerLauncher? mapPickerLauncher,
  }) : _service = service,
        _authService = authService,
        _faceValidationSettingsService = faceValidationSettingsService,
        _favoriteLoader = favoriteLoader,
        _mapPickerLauncher = mapPickerLauncher;

  final AdminUserService? _service;
  final AuthService? _authService;
  final FaceValidationSettingsService? _faceValidationSettingsService;
  final AdminMapFavoriteLoader? _favoriteLoader;
  final AdminMapPickerLauncher? _mapPickerLauncher;

  @override
  State<AdminUserManagementScreen> createState() =>
      _AdminUserManagementScreenState();
}

class _AdminUserManagementScreenState extends State<AdminUserManagementScreen> {
  late final AdminUserService _service;
  late final AuthService _authService;
  late final FaceValidationSettingsService _faceValidationSettingsService;
  bool _isLoading = true;
  bool _isBusy = false;
  bool _isBatchModeActive = false;
  List<AppUser> _users = const [];
  Set<String> _selectedUsernames = <String>{};
  MapLocationFavorite? _pendingBatchFavorite;
  final TextEditingController _searchController = TextEditingController();
  String _searchQuery = '';

  @override
  void initState() {
    super.initState();
    _service = widget._service ?? AdminUserService();
    _authService = widget._authService ?? AuthService();
    _faceValidationSettingsService =
        widget._faceValidationSettingsService ?? FaceValidationSettingsService();
    _searchController.addListener(_onSearchChanged);
    _refreshUsers();
  }

  @override
  void dispose() {
    _searchController.removeListener(_onSearchChanged);
    _searchController.dispose();
    super.dispose();
  }

  void _onSearchChanged() {
    final query = _searchController.text.trim().toLowerCase();
    if (query != _searchQuery) {
      setState(() => _searchQuery = query);
    }
  }

  List<AppUser> get _filteredUsers {
    if (_searchQuery.isEmpty) return _users;
    return _users.where((user) {
      final nama = user.fullName.toLowerCase();
      final nik = user.nikNip.toLowerCase();
      final jabatan = user.jabatan.toLowerCase();
      final lokasi = user.workLocation.toLowerCase();
      final username = user.username.toLowerCase();
      return nama.contains(_searchQuery) ||
          nik.contains(_searchQuery) ||
          jabatan.contains(_searchQuery) ||
          lokasi.contains(_searchQuery) ||
          username.contains(_searchQuery);
    }).toList(growable: false);
  }

  Widget _buildSearchBar() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
      child: TextField(
        controller: _searchController,
        decoration: InputDecoration(
          hintText: 'Cari nama, NIK, jabatan, lokasi...',
          prefixIcon: const Icon(Icons.search),
          suffixIcon: _searchQuery.isNotEmpty
              ? IconButton(
                  icon: const Icon(Icons.clear),
                  onPressed: () {
                    _searchController.clear();
                  },
                )
              : null,
          filled: true,
          fillColor: Theme.of(context).colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14),
            borderSide: BorderSide.none,
          ),
          contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        ),
      ),
    );
  }

  Future<void> _refreshUsers() async {
    setState(() => _isLoading = true);
    try {
      final users = await _service.fetchUsers();
      if (!mounted) return;
      final selectableUsernames = users
          .where(_isEligibleBatchTarget)
          .map((user) => user.username)
          .toSet();
      setState(() {
        _users = users;
        _selectedUsernames = _selectedUsernames
            .where(selectableUsernames.contains)
            .toSet();
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('Gagal memuat user: $e')));
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  bool _isEligibleBatchTarget(AppUser user) =>
      AppUser.normalizeRole(user.role) == 'user';

  List<AppUser> get _eligibleBatchUsers =>
      _users.where(_isEligibleBatchTarget).toList(growable: false);

  List<AppUser> get _selectedBatchUsers => _eligibleBatchUsers
      .where((user) => _selectedUsernames.contains(user.username))
      .toList(growable: false);

  bool get _hasBatchSelection => _selectedUsernames.isNotEmpty;

  bool get _allEligibleUsersSelected =>
      _eligibleBatchUsers.isNotEmpty &&
      _selectedUsernames.length == _eligibleBatchUsers.length;

  Future<List<MapLocationFavorite>> _loadBatchFavorites() async {
    final loader = widget._favoriteLoader;
    if (loader != null) {
      return loader();
    }

    final prefs = await SharedPreferences.getInstance();
    return MapLocationFavorite.listFromStorage(
      prefs.getString(kPrefMapLocationFavorites),
    );
  }

  void _toggleUserSelection(AppUser user, bool selected) {
    if (!_isEligibleBatchTarget(user)) return;
    setState(() {
      if (selected) {
        _selectedUsernames = {..._selectedUsernames, user.username};
      } else {
        _selectedUsernames = _selectedUsernames
            .where((username) => username != user.username)
            .toSet();
      }
    });
  }

  void _selectAllEligibleUsers() {
    if (_eligibleBatchUsers.isEmpty) return;
    setState(() {
      _selectedUsernames = _eligibleBatchUsers
          .map((user) => user.username)
          .toSet();
    });
  }

  void _clearSelection() {
    if (_selectedUsernames.isEmpty) return;
    setState(() => _selectedUsernames = <String>{});
  }

  Future<MapLocationFavorite?> _showBatchFavoriteChooser({
    required List<MapLocationFavorite> favorites,
  }) async {
    if (!_hasBatchSelection) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          const SnackBar(
            content: Text('Pilih minimal satu user untuk membuka aksi batch.'),
          ),
        );
      return null;
    }

    final seedUser = _selectedBatchUsers.isEmpty
        ? null
        : _selectedBatchUsers.first;
    var selectedFavorite = _pendingBatchFavorite;

    return showDialog<MapLocationFavorite>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            Future<void> openMapPicker() async {
              final seedRadius =
                  selectedFavorite?.radiusMeters ??
                  seedUser?.workRadiusMeters ??
                  200;
              final picked = await _openMapPicker(
                initialLat: _fallbackLat(
                  selectedFavorite?.latitude ?? seedUser?.workLat,
                ),
                initialLng: _fallbackLng(
                  selectedFavorite?.longitude ?? seedUser?.workLng,
                ),
                initialRadius: seedRadius > 0 ? seedRadius : 200,
              );
              if (picked == null || !mounted) return;

              final nextFavorite =
                  picked.favorite ??
                  MapLocationFavorite.create(
                    name: 'Pilihan dari Peta',
                    latitude: picked.latitude,
                    longitude: picked.longitude,
                    radiusMeters: picked.radiusMeters,
                  );

              setModalState(() => selectedFavorite = nextFavorite);
            }

            return AlertDialog(
              title: const Text('Pilih Favorit Batch'),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${_selectedUsernames.length} user siap menerima titik favorit yang dipilih pada langkah berikutnya.',
                    ),
                    const SizedBox(height: 16),
                    if (favorites.isEmpty)
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Theme.of(
                            context,
                          ).colorScheme.surfaceContainerHigh,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Text(
                          'Belum ada favorite lokal. Gunakan peta untuk membuat atau memilih titik.',
                        ),
                      )
                    else ...[
                      Text(
                        'Favorite Tersimpan',
                        style: Theme.of(context).textTheme.titleSmall?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 8),
                      ...favorites.map(
                        (favorite) => Padding(
                          padding: const EdgeInsets.only(bottom: 8),
                          child: InkWell(
                            borderRadius: BorderRadius.circular(14),
                            onTap: () {
                              setModalState(() => selectedFavorite = favorite);
                            },
                            child: Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(14),
                                color: selectedFavorite?.name == favorite.name
                                    ? Theme.of(
                                        context,
                                      ).colorScheme.primaryContainer
                                    : Theme.of(
                                        context,
                                      ).colorScheme.surfaceContainerLow,
                                border: Border.all(
                                  color: selectedFavorite?.name == favorite.name
                                      ? Theme.of(context).colorScheme.primary
                                      : Theme.of(
                                          context,
                                        ).colorScheme.outlineVariant,
                                ),
                              ),
                              child: Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Icon(
                                    selectedFavorite?.name == favorite.name
                                        ? Icons.check_circle
                                        : Icons.radio_button_unchecked,
                                    color:
                                        selectedFavorite?.name == favorite.name
                                        ? Theme.of(context).colorScheme.primary
                                        : Theme.of(context).colorScheme.outline,
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          favorite.name,
                                          style: Theme.of(context)
                                              .textTheme
                                              .titleSmall
                                              ?.copyWith(
                                                fontWeight: FontWeight.w700,
                                              ),
                                        ),
                                        const SizedBox(height: 2),
                                        Text(
                                          '${favorite.latitude.toStringAsFixed(6)}, ${favorite.longitude.toStringAsFixed(6)} • ${favorite.radiusMeters} m',
                                          style: Theme.of(
                                            context,
                                          ).textTheme.bodySmall,
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton.icon(
                        key: const ValueKey('batch-open-map-picker'),
                        onPressed: openMapPicker,
                        icon: const Icon(Icons.map_outlined),
                        label: const Text('Buka Peta untuk Buat/Pilih Favorit'),
                      ),
                    ),
                    const SizedBox(height: 16),
                    _buildBatchFavoriteSummary(
                      favorite: selectedFavorite,
                      selectedCount: _selectedUsernames.length,
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(),
                  child: const Text('Batal'),
                ),
                FilledButton(
                  key: const ValueKey('batch-confirm-favorite'),
                  onPressed: selectedFavorite == null
                      ? null
                      : () => Navigator.of(dialogContext).pop(selectedFavorite),
                  child: const Text('Konfirmasi Pilihan'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Future<void> _startBatchFavoriteFlow() async {
    if (!_hasBatchSelection) {
      return;
    }

    final favorites = await _loadBatchFavorites();
    if (!mounted) return;

    final chosenFavorite = await _showBatchFavoriteChooser(
      favorites: favorites,
    );
    if (chosenFavorite == null || !mounted) return;

    setState(() => _pendingBatchFavorite = chosenFavorite);
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(
            'Favorit batch "${chosenFavorite.name}" disiapkan untuk ${_selectedUsernames.length} user.',
          ),
        ),
      );
  }

  Future<void> _applyPendingBatchFavorite() async {
    if (_isBusy) return;

    final favorite = _pendingBatchFavorite;
    final targets = _selectedBatchUsers;

    if (favorite == null) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          const SnackBar(content: Text('Pilih favorit batch terlebih dahulu.')),
        );
      return;
    }

    if (targets.isEmpty) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          const SnackBar(
            content: Text(
              'Pilih minimal satu user untuk menjalankan aksi batch.',
            ),
          ),
        );
      return;
    }

    final failures = <_BatchApplyFailure>[];
    var successCount = 0;

    setState(() => _isBusy = true);

    try {
      final results = await _service.assignUserWorkLocationBatch(
        targetUsernames: targets.map((user) => user.username).toList(growable: false),
        locationName: favorite.name,
        workLat: favorite.latitude,
        workLng: favorite.longitude,
        workRadiusMeters: favorite.radiusMeters,
        isActive: true,
        setAsPrimary: true,
      );

      for (final result in results) {
        final applied = result['applied'] == true;
        final username = (result['username'] ?? '').toString();
        final message = (result['message'] ?? '').toString().trim();
        if (applied) {
          successCount += 1;
          continue;
        }
        failures.add(
          _BatchApplyFailure(
            username: username,
            reason: message.isEmpty ? 'Batch assignment gagal.' : message,
          ),
        );
      }

      if (!mounted) return;

      await _refreshUsers();
      if (!mounted) return;

      final failedUsernames = failures
          .map((failure) => failure.username)
          .toSet();
      final retryableFailedUsernames = _users
          .where(_isEligibleBatchTarget)
          .map((user) => user.username)
          .where(failedUsernames.contains)
          .toSet();
      final result = _BatchApplyResult(
        totalTargets: targets.length,
        successCount: successCount,
        failures: failures,
      );

      setState(() {
        _selectedUsernames = retryableFailedUsernames;
        _pendingBatchFavorite = retryableFailedUsernames.isEmpty
            ? null
            : favorite;
        _isBusy = false;
      });

      await _showBatchApplySummary(result);
    } finally {
      if (mounted && _isBusy) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _showBatchApplySummary(_BatchApplyResult result) async {
    final messenger = ScaffoldMessenger.of(context);
    messenger.hideCurrentSnackBar();
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          'Batch selesai: ${result.successCount} berhasil, ${result.failureCount} gagal.',
        ),
      ),
    );

    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        key: const ValueKey('batch-apply-summary-dialog'),
        title: const Text('Ringkasan Aksi Batch'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Total target: ${result.totalTargets} user'),
              const SizedBox(height: 4),
              Text('Berhasil: ${result.successCount}'),
              const SizedBox(height: 4),
              Text('Gagal: ${result.failureCount}'),
              if (result.failures.isNotEmpty) ...[
                const SizedBox(height: 12),
                const Text(
                  'Detail kegagalan:',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                ...result.failures.map(
                  (failure) => Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Text('• ${failure.username}: ${failure.reason}'),
                  ),
                ),
              ] else ...[
                const SizedBox(height: 12),
                const Text('Semua user terpilih berhasil diperbarui.'),
              ],
            ],
          ),
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('Tutup'),
          ),
        ],
      ),
    );
  }

  Widget _buildBatchFavoriteSummary({
    required MapLocationFavorite? favorite,
    required int selectedCount,
  }) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;

    return Container(
      key: const ValueKey('batch-favorite-summary'),
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: colorScheme.secondaryContainer.withValues(alpha: 0.55),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: colorScheme.secondary.withValues(alpha: 0.14),
        ),
      ),
      child: favorite == null
          ? Text(
              'Pilih favorite tersimpan atau ambil dari peta untuk melihat ringkasan sebelum konfirmasi.',
              style: theme.textTheme.bodyMedium,
            )
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  favorite.name,
                  style: theme.textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  'Koordinat: ${favorite.latitude.toStringAsFixed(6)}, ${favorite.longitude.toStringAsFixed(6)}',
                ),
                const SizedBox(height: 2),
                Text('Radius: ${favorite.radiusMeters} meter'),
                const SizedBox(height: 2),
                Text('Target terpilih: $selectedCount user'),
              ],
            ),
    );
  }

  Widget _buildSelectionControls() {
    final eligibleCount = _eligibleBatchUsers.length;
    if (eligibleCount == 0) return const SizedBox.shrink();

    return Card(
      margin: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: Row(
          children: [
            Checkbox(
              key: const ValueKey('batch-select-all'),
              value: _allEligibleUsersSelected,
              onChanged: _isBusy
                  ? null
                  : (val) {
                      if (val == true) {
                        _selectAllEligibleUsers();
                      } else {
                        _clearSelection();
                      }
                    },
            ),
            Expanded(
              child: Text(
                'Pilih Semua Target ($eligibleCount)',
                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
              ),
            ),
            if (_hasBatchSelection)
              TextButton(
                key: const ValueKey('batch-clear-selection'),
                onPressed: _isBusy ? null : _clearSelection,
                style: TextButton.styleFrom(
                  visualDensity: VisualDensity.compact,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                ),
                child: const Text('Bersihkan'),
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildBatchActionBar() {
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 180),
      child: !_hasBatchSelection
          ? const SizedBox.shrink()
          : Card(
              key: const ValueKey('batch-action-bar'),
              margin: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              color: Theme.of(context).colorScheme.secondaryContainer,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                child: Row(
                  children: [
                    CircleAvatar(
                      radius: 14,
                      backgroundColor: Theme.of(context).colorScheme.secondary.withValues(alpha: 0.14),
                      foregroundColor: Theme.of(context).colorScheme.secondary,
                      child: Text(
                        '${_selectedUsernames.length}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            _pendingBatchFavorite == null
                                ? 'Pilih favorit lokasi'
                                : '${_pendingBatchFavorite!.name} (${_pendingBatchFavorite!.radiusMeters}m)',
                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 4),
                    if (_pendingBatchFavorite == null)
                      FilledButton.icon(
                        key: const ValueKey('batch-action-entry'),
                        onPressed: _isBusy ? null : _startBatchFavoriteFlow,
                        icon: const Icon(Icons.group_work_outlined, size: 16),
                        label: const Text('Pilih', style: TextStyle(fontSize: 12)),
                        style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                      )
                    else ...[
                      OutlinedButton(
                        onPressed: _isBusy ? null : _startBatchFavoriteFlow,
                        style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                        child: const Text('Ganti', style: TextStyle(fontSize: 12)),
                      ),
                      const SizedBox(width: 6),
                      FilledButton(
                        key: const ValueKey('batch-apply-execute'),
                        onPressed: _isBusy ? null : _applyPendingBatchFavorite,
                        style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                        child: _isBusy
                            ? const SizedBox(
                                width: 12,
                                height: 12,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Text('Terapkan', style: TextStyle(fontSize: 12)),
                      ),
                    ],
                  ],
                ),
              ),
            ),
    );
  }

  Widget _buildUserCard(AppUser user) {
    final isEligible = _isEligibleBatchTarget(user);
    final isSelected = _selectedUsernames.contains(user.username);

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (_isBatchModeActive) ...[
                  if (isEligible)
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: Checkbox(
                        key: ValueKey('user-select-${user.username}'),
                        value: isSelected,
                        onChanged: _isBusy
                            ? null
                            : (value) =>
                                  _toggleUserSelection(user, value ?? false),
                      ),
                    )
                  else
                    Padding(
                      padding: const EdgeInsets.only(top: 8, right: 12, left: 4),
                      child: Tooltip(
                        message: 'Admin tidak bisa dipilih untuk aksi batch.',
                        child: Icon(
                          Icons.shield_outlined,
                          color: Theme.of(context).colorScheme.primary,
                        ),
                      ),
                    ),
                ],
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${user.fullName.isEmpty ? '-' : user.fullName} (${user.username})',
                        style: const TextStyle(fontWeight: FontWeight.bold),
                      ),
                      if (!isEligible) ...[
                        const SizedBox(height: 4),
                        Text(
                          'Role admin hanya untuk tampilan dan aksi per-user.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ],
                  ),
                ),
                Chip(label: Text(user.role)),
              ],
            ),
            const SizedBox(height: 8),
            Text('NIP/NIK: ${user.nikNip.isEmpty ? '-' : user.nikNip}'),
            const SizedBox(height: 4),
            Text('Jabatan: ${user.jabatan.isEmpty ? '-' : user.jabatan}'),
            const SizedBox(height: 4),
            Text('Lokasi: ${user.workLocation.isEmpty ? '-' : user.workLocation}'),
            const SizedBox(height: 4),
            Text(
              'Titik kerja: ${user.workLat?.toStringAsFixed(6) ?? '-'}, ${user.workLng?.toStringAsFixed(6) ?? '-'}',
            ),
            const SizedBox(height: 4),
            Text('Radius kerja: ${user.workRadiusMeters} meter'),
            const SizedBox(height: 10),
            Align(
              alignment: Alignment.centerRight,
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    OutlinedButton.icon(
                      onPressed: _isBusy
                          ? null
                          : () => _showSetRadiusDialog(user),
                      icon: const Icon(Icons.gps_fixed, size: 16),
                      label: const Text('Atur Radius', style: TextStyle(fontSize: 12)),
                      style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                    ),
                    const SizedBox(width: 6),
                    FilledButton.tonalIcon(
                      onPressed: _isBusy
                          ? null
                          : () => _showResetPasswordDialog(user),
                      icon: const Icon(Icons.password_outlined, size: 16),
                      label: const Text('Reset Password', style: TextStyle(fontSize: 12)),
                      style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                    ),
                    const SizedBox(width: 6),
                    FilledButton.tonalIcon(
                      onPressed: _isBusy
                          ? null
                          : () => _showSpecialUserLocationsDialog(user),
                      icon: const Icon(Icons.add_location_alt_outlined, size: 16),
                      label: const Text('Tambahkan User Khusus', style: TextStyle(fontSize: 12)),
                      style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                    ),
                    const SizedBox(width: 6),
                    FilledButton.tonalIcon(
                      onPressed: _isBusy ? null : () => _showEditUserDataDialog(user),
                      icon: const Icon(Icons.edit_note, size: 16),
                      label: const Text('Edit Data', style: TextStyle(fontSize: 12)),
                      style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                    ),
                    const SizedBox(width: 6),
                    FilledButton.tonalIcon(
                      onPressed: _isBusy
                          ? null
                          : () async {
                              final lat = user.workLat;
                              final lng = user.workLng;
                              if (lat == null || lng == null) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(
                                    content: Text('User belum memiliki titik kerja valid.'),
                                  ),
                                );
                                return;
                              }
                              await Navigator.of(context).push<void>(
                                MaterialPageRoute(
                                  builder: (_) => MapPickerScreen(
                                    args: MapPickerArgs(
                                      initialLat: lat,
                                      initialLng: lng,
                                      initialRadius: user.workRadiusMeters > 0 ? user.workRadiusMeters : 200,
                                      isViewOnly: true,
                                    ),
                                  ),
                                ),
                              );
                            },
                      icon: const Icon(Icons.map_outlined, size: 16),
                      label: const Text('Lihat Posisi', style: TextStyle(fontSize: 12)),
                      style: FilledButton.styleFrom(visualDensity: VisualDensity.compact),
                    ),
                    const SizedBox(width: 6),
                    FilledButton.tonalIcon(
                      onPressed: _isBusy ? null : () => _confirmDeleteUser(user),
                      icon: const Icon(Icons.delete_outline, size: 16),
                      label: const Text('Hapus', style: TextStyle(fontSize: 12)),
                      style: FilledButton.styleFrom(
                        foregroundColor: Colors.red[800],
                        visualDensity: VisualDensity.compact,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<MapPickerResult?> _openMapPicker({
    required double initialLat,
    required double initialLng,
    required int initialRadius,
  }) async {
    final args = MapPickerArgs(
      initialLat: initialLat,
      initialLng: initialLng,
      initialRadius: initialRadius,
    );
    final launcher = widget._mapPickerLauncher;
    if (launcher != null) {
      return launcher(args);
    }

    final result = await Navigator.of(context).push<MapPickerResult>(
      MaterialPageRoute(builder: (_) => MapPickerScreen(args: args)),
    );
    return result;
  }

  double _fallbackLat(double? value) {
    if (value == null || value < -90 || value > 90) {
      return kDefaultMapLatTarakan;
    }
    return value;
  }

  double _fallbackLng(double? value) {
    if (value == null || value < -180 || value > 180) {
      return kDefaultMapLngTarakan;
    }
    return value;
  }

  bool _isValidWorkRadius(int radius) {
    return radius >= kMinWorkRadiusMeters && radius <= kMaxWorkRadiusMeters;
  }

  Future<void> _showSpecialUserLocationsDialog(AppUser user) async {
    final locationNameController = TextEditingController();
    final radiusController = TextEditingController(
      text: user.workRadiusMeters > 0 ? user.workRadiusMeters.toString() : '200',
    );
    double? selectedLat = user.workLat;
    double? selectedLng = user.workLng;
    var locations = <UserWorkLocation>[];
    var didLoad = false;
    var isDialogBusy = false;

    await showDialog<void>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            Future<void> loadLocations() async {
              setModalState(() => isDialogBusy = true);
              try {
                final result = await _service.listUserWorkLocations(
                  targetUsername: user.username,
                );
                if (!dialogContext.mounted) return;
                setModalState(() {
                  locations = result;
                  didLoad = true;
                });
              } catch (e) {
                if (!dialogContext.mounted) return;
                ScaffoldMessenger.of(dialogContext).showSnackBar(
                  SnackBar(content: Text('Gagal memuat multi radius user: $e')),
                );
              } finally {
                if (dialogContext.mounted) {
                  setModalState(() => isDialogBusy = false);
                }
              }
            }

            Future<void> openMapPicker() async {
              final currentRadius =
                  int.tryParse(radiusController.text.trim()) ?? user.workRadiusMeters;
              final picked = await _openMapPicker(
                initialLat: _fallbackLat(selectedLat ?? user.workLat),
                initialLng: _fallbackLng(selectedLng ?? user.workLng),
                initialRadius: currentRadius > 0 ? currentRadius : 200,
              );
              if (picked == null || !dialogContext.mounted) return;

              setModalState(() {
                selectedLat = picked.latitude;
                selectedLng = picked.longitude;
                radiusController.text = picked.radiusMeters.toString();
                if (locationNameController.text.trim().isEmpty) {
                  locationNameController.text =
                      picked.favorite?.name ?? 'Titik ${locations.length + 1}';
                }
              });
            }

            Future<void> saveLocation() async {
              final locationName = locationNameController.text.trim();
              final lat = selectedLat;
              final lng = selectedLng;
              final radius = int.tryParse(radiusController.text.trim()) ?? 0;

              if (locationName.isEmpty || lat == null || lng == null || !_isValidWorkRadius(radius)) {
                ScaffoldMessenger.of(dialogContext).showSnackBar(
                  SnackBar(
                    content: Text(
                      'Nama titik, koordinat, dan radius wajib valid ($kMinWorkRadiusMeters - $kMaxWorkRadiusMeters meter).',
                    ),
                  ),
                );
                return;
              }

              setModalState(() => isDialogBusy = true);
              try {
                final result = await _service.upsertUserWorkLocation(
                  targetUsername: user.username,
                  locationName: locationName,
                  workLat: lat,
                  workLng: lng,
                  workRadiusMeters: radius,
                  isActive: true,
                  setAsPrimary: locations.isEmpty,
                );

                if (!dialogContext.mounted) return;
                setModalState(() {
                  locations = result;
                  locationNameController.clear();
                });
                await _refreshUsers();
                if (!dialogContext.mounted) return;
                ScaffoldMessenger.of(dialogContext).showSnackBar(
                  const SnackBar(
                    content: Text('Titik multi radius berhasil ditambahkan.'),
                  ),
                );
              } catch (e) {
                if (!dialogContext.mounted) return;
                ScaffoldMessenger.of(dialogContext).showSnackBar(
                  SnackBar(content: Text('Gagal menyimpan titik multi radius: $e')),
                );
              } finally {
                if (dialogContext.mounted) {
                  setModalState(() => isDialogBusy = false);
                }
              }
            }

            Future<void> deleteLocation(UserWorkLocation location) async {
              setModalState(() => isDialogBusy = true);
              try {
                final result = await _service.deleteUserWorkLocation(
                  targetUsername: user.username,
                  locationName: location.locationName,
                );

                if (!dialogContext.mounted) return;
                setModalState(() {
                  locations = result;
                });
                await _refreshUsers();
                if (!dialogContext.mounted) return;
                ScaffoldMessenger.of(dialogContext).showSnackBar(
                  SnackBar(
                    content: Text(
                      'Titik "${location.locationName}" berhasil dihapus.',
                    ),
                  ),
                );
              } catch (e) {
                if (!dialogContext.mounted) return;
                ScaffoldMessenger.of(dialogContext).showSnackBar(
                  SnackBar(content: Text('Gagal menghapus titik multi radius: $e')),
                );
              } finally {
                if (dialogContext.mounted) {
                  setModalState(() => isDialogBusy = false);
                }
              }
            }

            if (!didLoad && !isDialogBusy) {
              WidgetsBinding.instance.addPostFrameCallback((_) {
                if (dialogContext.mounted && !didLoad) {
                  loadLocations();
                }
              });
            }

            return AlertDialog(
              title: Text('Tambahkan User Khusus: ${user.username}'),
              content: SizedBox(
                width: 520,
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'User terpilih bisa memiliki beberapa titik radius. Pilih titik lewat peta seperti flow user biasa, lalu kelola daftar titik di bawah.',
                      ),
                      const SizedBox(height: 16),
                      TextField(
                        controller: locationNameController,
                        decoration: const InputDecoration(
                          labelText: 'Nama Titik / Lokasi',
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Koordinat: ${selectedLat?.toStringAsFixed(6) ?? '-'}, ${selectedLng?.toStringAsFixed(6) ?? '-'}',
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: radiusController,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Radius (meter)',
                        ),
                      ),
                      const SizedBox(height: 12),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          OutlinedButton.icon(
                            onPressed: isDialogBusy ? null : openMapPicker,
                            icon: const Icon(Icons.map),
                            label: const Text('Pilih Titik via Peta'),
                          ),
                          FilledButton.tonalIcon(
                            onPressed: isDialogBusy ? null : saveLocation,
                            icon: const Icon(Icons.add_location_alt_outlined),
                            label: const Text('Tambah Titik'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 20),
                      Text(
                        'List Multi Radius',
                        style: Theme.of(context).textTheme.titleSmall,
                      ),
                      const SizedBox(height: 8),
                      if (isDialogBusy && !didLoad)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 16),
                          child: Center(child: CircularProgressIndicator()),
                        )
                      else if (locations.isEmpty)
                        const Text('Belum ada titik multi radius untuk user ini.')
                      else
                        Column(
                          children: locations.map((location) {
                            return Card(
                              margin: const EdgeInsets.only(bottom: 8),
                              child: ListTile(
                                title: Text(location.locationName),
                                subtitle: Text(
                                  '${location.effectiveWorkLabel}\n${location.latitude.toStringAsFixed(6)}, ${location.longitude.toStringAsFixed(6)} · ${location.radiusMeters} m',
                                ),
                                isThreeLine: true,
                                trailing: IconButton(
                                  tooltip: 'Hapus titik',
                                  onPressed: isDialogBusy
                                      ? null
                                      : () => deleteLocation(location),
                                  icon: const Icon(Icons.delete_outline),
                                ),
                              ),
                            );
                          }).toList(growable: false),
                        ),
                    ],
                  ),
                ),
              ),
              actions: [
                TextButton(
                  onPressed: isDialogBusy
                      ? null
                      : () => Navigator.of(dialogContext).pop(),
                  child: const Text('Tutup'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Future<void> _clearOwnHistory() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Bersihkan Riwayat Lokal'),
        content: const Text(
          'Hapus data riwayat absensi lokal di perangkat admin ini?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Hapus'),
          ),
        ],
      ),
    );

    if (confirm != true) return;

    await _authService.clearOwnLocalHistory();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Riwayat lokal admin berhasil dibersihkan.'),
      ),
    );
  }

  Future<void> _confirmDeleteUser(AppUser user) async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Hapus User'),
        content: Text('Yakin ingin menghapus user "${user.username}"?'),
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

    setState(() => _isBusy = true);
    try {
      await _service.deleteUser(targetUsername: user.username);
      if (!mounted) return;
      await _refreshUsers();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('User ${user.username} berhasil dihapus.')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('Gagal menghapus user: $e')));
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _showResetPasswordDialog(AppUser user) async {
    final passwordController = TextEditingController(text: user.username);

    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Reset Password: ${user.username}'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Align(
              alignment: Alignment.centerLeft,
              child: Text('Masukkan password baru untuk user ini.'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: passwordController,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: 'Password baru',
                border: OutlineInputBorder(),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: _isBusy ? null : () => Navigator.of(context).pop(),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: _isBusy
                ? null
                : () async {
                    final newPassword = passwordController.text.trim();
                    if (newPassword.length < 4) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text('Password baru minimal 4 karakter.'),
                        ),
                      );
                      return;
                    }

                    setState(() => _isBusy = true);
                    try {
                      await _service.resetUserPassword(
                        targetUsername: user.username,
                        newPassword: newPassword,
                      );
                      if (!context.mounted) return;
                      Navigator.of(context).pop();
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            'Password user ${user.username} berhasil direset.',
                          ),
                        ),
                      );
                    } catch (e) {
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text('Gagal reset password user: $e'),
                        ),
                      );
                    } finally {
                      if (mounted) {
                        setState(() => _isBusy = false);
                      }
                    }
                  },
            child: const Text('Reset Password'),
          ),
        ],
      ),
    );
  }

  Future<void> _showEditUserDataDialog(AppUser user) async {
    final nikController = TextEditingController(text: user.nikNip);
    final jabatanController = TextEditingController(text: user.jabatan);
    final lokasiController = TextEditingController(text: user.workLocation);

    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Edit Data: ${user.username}'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: nikController,
                decoration: const InputDecoration(
                  labelText: 'NIP/NIK',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: jabatanController,
                decoration: const InputDecoration(
                  labelText: 'Jabatan / Tipe Pegawai',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: lokasiController,
                decoration: const InputDecoration(
                  labelText: 'Lokasi Penempatan',
                  border: OutlineInputBorder(),
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: _isBusy ? null : () => Navigator.of(context).pop(),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: _isBusy
                ? null
                : () async {
                    setState(() => _isBusy = true);
                    try {
                      await _service.editUserData(
                        targetUsername: user.username,
                        newNikNip: nikController.text,
                        newJabatan: jabatanController.text,
                        newWorkLocation: lokasiController.text,
                      );
                      if (!context.mounted) return;
                      Navigator.of(context).pop();
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            'Data user ${user.username} berhasil diubah.',
                          ),
                        ),
                      );
                      _refreshUsers();
                    } catch (e) {
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text('Gagal mengubah data: $e'),
                        ),
                      );
                    } finally {
                      if (mounted) {
                        setState(() => _isBusy = false);
                      }
                    }
                  },
            child: const Text('Simpan'),
          ),
        ],
      ),
    );
  }

  Future<void> _showAddUserDialog() async {
    final usernameController = TextEditingController();
    final passwordController = TextEditingController();
    final fullNameController = TextEditingController();
    final nikController = TextEditingController();
    final jabatanController = TextEditingController();
    final lokasiController = TextEditingController();
    final latController = TextEditingController();
    final lngController = TextEditingController();
    final radiusController = TextEditingController(text: '200');
    String role = 'user';
    double? selectedLat;
    double? selectedLng;

    await showDialog<void>(
      context: context,
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return AlertDialog(
              title: const Text('Tambah User'),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextField(
                      controller: usernameController,
                      decoration: const InputDecoration(labelText: 'Username'),
                    ),
                    TextField(
                      controller: passwordController,
                      obscureText: true,
                      decoration: const InputDecoration(labelText: 'Password'),
                    ),
                    TextField(
                      controller: fullNameController,
                      decoration: const InputDecoration(
                        labelText: 'Nama Lengkap',
                      ),
                    ),
                    TextField(
                      controller: nikController,
                      decoration: const InputDecoration(labelText: 'NIP/NIK'),
                    ),
                    TextField(
                      controller: jabatanController,
                      decoration: const InputDecoration(labelText: 'Jabatan / Tipe Pegawai'),
                    ),
                    TextField(
                      controller: lokasiController,
                      decoration: const InputDecoration(labelText: 'Lokasi Kerja'),
                    ),
                    DropdownButtonFormField<String>(
                      initialValue: role,
                      decoration: const InputDecoration(labelText: 'Role'),
                      items: const [
                        DropdownMenuItem(value: 'user', child: Text('user')),
                        DropdownMenuItem(value: 'admin', child: Text('admin')),
                      ],
                      onChanged: (value) {
                        if (value == null) return;
                        setModalState(() => role = value);
                      },
                    ),
                    TextField(
                      controller: latController,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      decoration: const InputDecoration(
                        labelText: 'Titik Kerja Latitude (opsional)',
                      ),
                      onChanged: (value) {
                        selectedLat = double.tryParse(value.trim());
                      },
                    ),
                    TextField(
                      controller: lngController,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      decoration: const InputDecoration(
                        labelText: 'Titik Kerja Longitude (opsional)',
                      ),
                      onChanged: (value) {
                        selectedLng = double.tryParse(value.trim());
                      },
                    ),
                    TextField(
                      controller: radiusController,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Radius Kerja (meter)',
                      ),
                    ),
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: _isBusy
                          ? null
                          : () async {
                              final currentRadius =
                                  int.tryParse(radiusController.text.trim()) ??
                                  200;
                              final parsedLat = double.tryParse(
                                latController.text.trim(),
                              );
                              final parsedLng = double.tryParse(
                                lngController.text.trim(),
                              );
                              final picked = await _openMapPicker(
                                initialLat: _fallbackLat(
                                  selectedLat ?? parsedLat,
                                ),
                                initialLng: _fallbackLng(
                                  selectedLng ?? parsedLng,
                                ),
                                initialRadius: currentRadius > 0
                                    ? currentRadius
                                    : 200,
                              );
                              if (picked == null || !mounted) return;
                              setModalState(() {
                                selectedLat = picked.latitude;
                                selectedLng = picked.longitude;
                                latController.text = picked.latitude.toString();
                                lngController.text = picked.longitude
                                    .toString();
                                radiusController.text = picked.radiusMeters
                                    .toString();
                              });
                            },
                      icon: const Icon(Icons.map),
                      label: const Text('Pilih Lokasi via Peta'),
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(context).pop(),
                  child: const Text('Batal'),
                ),
                FilledButton(
                  onPressed: _isBusy
                      ? null
                      : () async {
                          final username = usernameController.text.trim();
                          final password = passwordController.text.trim();
                          final radius =
                              int.tryParse(radiusController.text.trim()) ?? 0;
                          if (username.isEmpty ||
                              password.isEmpty ||
                              !_isValidWorkRadius(radius)) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: Text(
                                  'Username, password, dan radius wajib valid ($kMinWorkRadiusMeters - $kMaxWorkRadiusMeters meter).',
                                ),
                              ),
                            );
                            return;
                          }

                          setState(() => _isBusy = true);
                          try {
                            await _service.createUser(
                              username: username,
                              password: password,
                              fullName: fullNameController.text,
                              nikNip: nikController.text,
                              role: role,
                              jabatan: jabatanController.text,
                              workLocation: lokasiController.text,
                              workLat:
                                  selectedLat ??
                                  double.tryParse(latController.text.trim()),
                              workLng:
                                  selectedLng ??
                                  double.tryParse(lngController.text.trim()),
                              workRadiusMeters: radius,
                            );

                            if (!context.mounted) return;
                            Navigator.of(context).pop();
                            await _refreshUsers();
                            if (!context.mounted) return;
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text('User berhasil ditambahkan.'),
                              ),
                            );
                          } catch (e) {
                            if (!context.mounted) return;
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(content: Text('Gagal tambah user: $e')),
                            );
                          } finally {
                            if (mounted) {
                              setState(() => _isBusy = false);
                            }
                          }
                        },
                  child: const Text('Simpan'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Future<void> _showSetRadiusDialog(AppUser user) async {
    final latController = TextEditingController(
      text: user.workLat?.toString() ?? '',
    );
    final lngController = TextEditingController(
      text: user.workLng?.toString() ?? '',
    );
    final radiusController = TextEditingController(
      text: user.workRadiusMeters.toString(),
    );
    double? selectedLat = user.workLat;
    double? selectedLng = user.workLng;

    await showDialog<void>(
      context: context,
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return AlertDialog(
              title: Text('Atur Radius: ${user.username}'),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    TextField(
                      controller: latController,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      decoration: const InputDecoration(labelText: 'Latitude'),
                      onChanged: (value) {
                        selectedLat = double.tryParse(value.trim());
                      },
                    ),
                    TextField(
                      controller: lngController,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      decoration: const InputDecoration(labelText: 'Longitude'),
                      onChanged: (value) {
                        selectedLng = double.tryParse(value.trim());
                      },
                    ),
                    TextField(
                      controller: radiusController,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Radius (meter)',
                      ),
                    ),
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: _isBusy
                          ? null
                          : () async {
                              final currentRadius =
                                  int.tryParse(radiusController.text.trim()) ??
                                  user.workRadiusMeters;
                              final parsedLat = double.tryParse(
                                latController.text.trim(),
                              );
                              final parsedLng = double.tryParse(
                                lngController.text.trim(),
                              );
                              final picked = await _openMapPicker(
                                initialLat: _fallbackLat(
                                  selectedLat ?? parsedLat,
                                ),
                                initialLng: _fallbackLng(
                                  selectedLng ?? parsedLng,
                                ),
                                initialRadius: currentRadius > 0
                                    ? currentRadius
                                    : 200,
                              );
                              if (picked == null || !mounted) return;
                              setModalState(() {
                                selectedLat = picked.latitude;
                                selectedLng = picked.longitude;
                                latController.text = picked.latitude.toString();
                                lngController.text = picked.longitude
                                    .toString();
                                radiusController.text = picked.radiusMeters
                                    .toString();
                              });
                            },
                      icon: const Icon(Icons.map),
                      label: const Text('Pilih Lokasi via Peta'),
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(context).pop(),
                  child: const Text('Batal'),
                ),
                FilledButton(
                  onPressed: _isBusy
                      ? null
                      : () async {
                          final lat =
                              selectedLat ??
                              double.tryParse(latController.text.trim());
                          final lng =
                              selectedLng ??
                              double.tryParse(lngController.text.trim());
                          final radius =
                              int.tryParse(radiusController.text.trim()) ?? 0;
                          if (lat == null ||
                              lng == null ||
                              !_isValidWorkRadius(radius)) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: Text(
                                  'Latitude, longitude, dan radius wajib valid ($kMinWorkRadiusMeters - $kMaxWorkRadiusMeters meter).',
                                ),
                              ),
                            );
                            return;
                          }

                          setState(() => _isBusy = true);
                          try {
                            await _service.updateUserRadius(
                              targetUsername: user.username,
                              workLat: lat,
                              workLng: lng,
                              workRadiusMeters: radius,
                            );

                            if (!context.mounted) return;
                            Navigator.of(context).pop();
                            await _refreshUsers();
                            if (!context.mounted) return;
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text(
                                  'Radius kerja berhasil diperbarui.',
                                ),
                              ),
                            );
                          } catch (e) {
                            if (!context.mounted) return;
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: Text('Gagal update radius: $e'),
                              ),
                            );
                          } finally {
                            if (mounted) {
                              setState(() => _isBusy = false);
                            }
                          }
                        },
                  child: const Text('Simpan'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Future<void> _showPermissionSettingsDialog() async {
    if (_isBusy) return;

    final scaffoldMessenger = ScaffoldMessenger.of(context);

    setState(() => _isBusy = true);

    Map<String, bool> currentPerms;
    try {
      currentPerms = await _service.fetchSpecialAttendancePermissions();
    } catch (e) {
      if (!mounted) return;
      setState(() => _isBusy = false);
      scaffoldMessenger.showSnackBar(
        SnackBar(content: Text('Gagal memuat pengaturan: $e')),
      );
      return;
    }

    if (!mounted) return;
    setState(() => _isBusy = false);

    var izin = currentPerms['izin'] ?? true;
    var sakit = currentPerms['sakit'] ?? true;
    var cuti = currentPerms['cuti'] ?? true;

    await showDialog<void>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return AlertDialog(
              title: const Text('Pengaturan Pengajuan Khusus'),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Aktifkan atau nonaktifkan tipe pengajuan yang tersedia untuk semua pegawai.',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 16),
                  CheckboxListTile(
                    title: const Text('Izin'),
                    subtitle: const Text('Pegawai dapat mengajukan izin'),
                    value: izin,
                    onChanged: (v) => setModalState(() => izin = v ?? true),
                  ),
                  CheckboxListTile(
                    title: const Text('Sakit'),
                    subtitle: const Text('Pegawai dapat mengajukan sakit'),
                    value: sakit,
                    onChanged: (v) => setModalState(() => sakit = v ?? true),
                  ),
                  CheckboxListTile(
                    title: const Text('Cuti'),
                    subtitle: const Text('Pegawai dapat mengajukan cuti'),
                    value: cuti,
                    onChanged: (v) => setModalState(() => cuti = v ?? true),
                  ),
                  if (!izin && !sakit && !cuti)
                    Padding(
                      padding: const EdgeInsets.only(top: 12),
                      child: Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Colors.orange.withValues(alpha: 0.15),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: Colors.orange.withValues(alpha: 0.4)),
                        ),
                        child: const Row(
                          children: [
                            Icon(Icons.warning_amber, color: Colors.orange, size: 20),
                            SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Semua tipe dinonaktifkan. Menu pengajuan akan hilang dari Dashboard pegawai.',
                                style: TextStyle(fontSize: 13),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(),
                  child: const Text('Batal'),
                ),
                FilledButton(
                  onPressed: () async {
                    Navigator.of(dialogContext).pop();
                    setState(() => _isBusy = true);
                    try {
                      await _service.updateSpecialAttendancePermissions(
                        izin: izin,
                        sakit: sakit,
                        cuti: cuti,
                      );
                      // Update cache lokal admin juga
                      final prefs = await SharedPreferences.getInstance();
                      await prefs.setBool(kPrefSpecialPermIzin, izin);
                      await prefs.setBool(kPrefSpecialPermSakit, sakit);
                      await prefs.setBool(kPrefSpecialPermCuti, cuti);
                      if (!mounted) return;
                      scaffoldMessenger.showSnackBar(
                        const SnackBar(
                          content: Text('Pengaturan pengajuan berhasil disimpan.'),
                        ),
                      );
                    } catch (e) {
                      if (!mounted) return;
                      scaffoldMessenger.showSnackBar(
                        SnackBar(content: Text('Gagal menyimpan pengaturan: $e')),
                      );
                    } finally {
                      if (mounted) setState(() => _isBusy = false);
                    }
                  },
                  child: const Text('Simpan'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Future<void> _showFaceValidationSettingsDialog() async {
    if (_isBusy) return;

    final scaffoldMessenger = ScaffoldMessenger.of(context);

    setState(() => _isBusy = true);

    int currentMinimumQualityScore;
    try {
      currentMinimumQualityScore =
          await _faceValidationSettingsService.loadResolvedMinimumQualityScore();
    } catch (e) {
      if (!mounted) return;
      setState(() => _isBusy = false);
      scaffoldMessenger.showSnackBar(
        SnackBar(content: Text('Gagal memuat pengaturan selfie: $e')),
      );
      return;
    }

    if (!mounted) return;
    setState(() => _isBusy = false);

    var thresholdInput = currentMinimumQualityScore.toString();
    String? validationMessage;

    await showDialog<void>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return AlertDialog(
              scrollable: true,
              title: const Text('Pengaturan Validasi Selfie'),
              content: SizedBox(
                width: 420,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Atur batas minimal kualitas/confidence wajah untuk selfie absensi. Nilai ini dipakai bersama oleh Android dan web.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 16),
                    TextFormField(
                      initialValue: thresholdInput,
                      keyboardType: TextInputType.number,
                      onChanged: (value) {
                        setModalState(() {
                          thresholdInput = value;
                          if (validationMessage != null) {
                            validationMessage = null;
                          }
                        });
                      },
                      decoration: InputDecoration(
                        labelText: 'Minimal kualitas wajah (%)',
                        helperText:
                            'Masukkan angka $kFaceMinimumQualityScoreMin - $kFaceMinimumQualityScoreMax. Semakin tinggi nilainya, selfie akan makin ketat.',
                        errorText: validationMessage,
                      ),
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(dialogContext).pop(),
                  child: const Text('Batal'),
                ),
                FilledButton(
                  onPressed: () async {
                    final parsedValue = int.tryParse(thresholdInput.trim());

                    if (parsedValue == null ||
                        parsedValue < kFaceMinimumQualityScoreMin ||
                        parsedValue > kFaceMinimumQualityScoreMax) {
                      setModalState(() {
                        validationMessage =
                            'Masukkan angka $kFaceMinimumQualityScoreMin - $kFaceMinimumQualityScoreMax.';
                      });
                      return;
                    }

                    Navigator.of(dialogContext).pop();
                    setState(() => _isBusy = true);

                    try {
                      final savedValue = await _service.updateFaceMinimumQualityScore(
                        minimumQualityScore: parsedValue,
                      );
                      await _faceValidationSettingsService.cacheMinimumQualityScore(
                        savedValue,
                      );
                      if (!mounted) return;
                      scaffoldMessenger.showSnackBar(
                        SnackBar(
                          content: Text(
                            'Minimal validasi selfie disimpan ke $savedValue% untuk Android dan web.',
                          ),
                        ),
                      );
                    } catch (e) {
                      if (!mounted) return;
                      scaffoldMessenger.showSnackBar(
                        SnackBar(
                          content: Text('Gagal menyimpan pengaturan selfie: $e'),
                        ),
                      );
                    } finally {
                      if (mounted) setState(() => _isBusy = false);
                    }
                  },
                  child: const Text('Simpan'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Manajemen User (Admin)'),
        actions: [
          IconButton(
            onPressed: () {
              setState(() {
                _isBatchModeActive = !_isBatchModeActive;
                if (!_isBatchModeActive) {
                  _clearSelection();
                }
              });
            },
            icon: Icon(_isBatchModeActive ? Icons.group_work : Icons.group_work_outlined),
            tooltip: 'Mode Batch',
          ),
          IconButton(
            onPressed: _isBusy ? null : _showPermissionSettingsDialog,
            icon: const Icon(Icons.tune),
            tooltip: 'Pengaturan Pengajuan',
          ),
          IconButton(
            onPressed: _isBusy ? null : _showFaceValidationSettingsDialog,
            icon: const Icon(Icons.face_retouching_natural),
            tooltip: 'Validasi Selfie',
          ),
          IconButton(
            onPressed: _isBusy ? null : _clearOwnHistory,
            icon: const Icon(Icons.cleaning_services),
            tooltip: 'Bersihkan Riwayat Lokal Saya',
          ),
          IconButton(
            onPressed: _isLoading ? null : _refreshUsers,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _isBusy ? null : _showAddUserDialog,
        icon: const Icon(Icons.person_add),
        label: const Text('Tambah User'),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _users.isEmpty
          ? const Center(child: Text('Belum ada user.'))
          : Column(
              children: [
                _buildSearchBar(),
                if (_isBatchModeActive) ...[
                  _buildSelectionControls(),
                  _buildBatchActionBar(),
                ],
                if (_searchQuery.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
                    child: Row(
                      children: [
                        Icon(Icons.filter_list, size: 16, color: Theme.of(context).colorScheme.primary),
                        const SizedBox(width: 6),
                        Text(
                          '${_filteredUsers.length} dari ${_users.length} user ditampilkan',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            color: Theme.of(context).colorScheme.primary,
                          ),
                        ),
                      ],
                    ),
                  ),
                Expanded(
                  child: CustomScrollView(
                    slivers: [
                      if (_filteredUsers.isEmpty && _searchQuery.isNotEmpty)
                        SliverFillRemaining(
                          hasScrollBody: false,
                          child: Center(
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(Icons.search_off, size: 48, color: Theme.of(context).colorScheme.outline),
                                const SizedBox(height: 12),
                                Text(
                                  'Tidak ditemukan user untuk "$_searchQuery"',
                                  style: TextStyle(color: Theme.of(context).colorScheme.outline, fontWeight: FontWeight.w600),
                                ),
                              ],
                            ),
                          ),
                        )
                      else
                        SliverPadding(
                          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                          sliver: SliverList(
                            delegate: SliverChildBuilderDelegate(
                              (context, index) {
                                return Padding(
                                  padding: EdgeInsets.only(
                                    bottom: index < _filteredUsers.length - 1 ? 10 : 0,
                                  ),
                                  child: _buildUserCard(_filteredUsers[index]),
                                );
                              },
                              childCount: _filteredUsers.length,
                            ),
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

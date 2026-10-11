import 'package:flutter/material.dart';

import '../models/user_profile.dart';
import '../services/auth_service.dart';
import '../services/profile_service.dart';

class ProfileSettingsScreen extends StatefulWidget {
  const ProfileSettingsScreen({
    super.key,
    ProfileService? profileService,
    AuthService? authService,
  }) : _profileService = profileService,
       _authService = authService;

  final ProfileService? _profileService;
  final AuthService? _authService;

  @override
  State<ProfileSettingsScreen> createState() => _ProfileSettingsScreenState();
}

class _ProfileSettingsScreenState extends State<ProfileSettingsScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameController = TextEditingController();
  final _usernameNikController = TextEditingController();
  final _identityNumberController = TextEditingController();
  final _workLocationController = TextEditingController();
  final _jabatanController = TextEditingController();
  final _statusPegawaiController = TextEditingController();

  late final ProfileService _profileService;
  late final AuthService _authService;

  String _employeeType = 'ASN';
  String _identityType = ProfileService.combinedIdentityType;
  String _snvt = '';
  String _jabatan = '';
  String _statusPegawai = '';
  bool _isLoading = true;
  bool _isSaving = false;
  UserProfile? _permanentProfile;

  @override
  void initState() {
    super.initState();
    _profileService = widget._profileService ?? ProfileService();
    _authService = widget._authService ?? AuthService();
    _loadProfile();
  }

  Future<void> _loadProfile() async {
    final profile = await _profileService.loadProfile();
    _permanentProfile = profile;

    _nameController.text = profile.name;
    _employeeType = profile.employeeType;
    _identityType = profile.identityType;
    _identityNumberController.text = profile.identityNumber;
    _usernameNikController.text = profile.identityNumber;
    _workLocationController.text = profile.workLocation;
    _snvt = profile.snvt;
    _jabatan = profile.jabatan;
    _statusPegawai = profile.statusPegawai;
    _jabatanController.text = _jabatan;
    _statusPegawaiController.text = _statusPegawai;

    if (!mounted) return;
    setState(() => _isLoading = false);
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;

    final serverProfile = _permanentProfile;
    if (serverProfile == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Profil server belum dimuat. Coba lagi.')),
      );
      return;
    }

    final profile = UserProfile(
      name: serverProfile.name,
      employeeType: _employeeType,
      identityType: _identityType,
      identityNumber: _identityNumberController.text,
      workLocation: serverProfile.workLocation,
      snvt: _snvt,
      jabatan: serverProfile.jabatan,
      statusPegawai: serverProfile.statusPegawai,
    );

    final validationError = _profileService.validate(profile);
    if (validationError != null) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(validationError)));
      return;
    }

    setState(() => _isSaving = true);
    try {
      await _profileService.saveProfile(profile);
    } catch (e) {
      if (!mounted) return;
      setState(() => _isSaving = false);
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('Gagal simpan profile: $e')));
      return;
    }
    if (!mounted) return;
    setState(() => _isSaving = false);

    ScaffoldMessenger.of(
      context,
    ).showSnackBar(const SnackBar(content: Text('Profile berhasil disimpan.')));
    Navigator.pop(context, true);
  }

  Future<void> _showChangePasswordDialog() async {
    final currentPasswordController = TextEditingController();
    final newPasswordController = TextEditingController();
    final confirmPasswordController = TextEditingController();

    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Ganti Password'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: currentPasswordController,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: 'Password lama',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: newPasswordController,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: 'Password baru',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: confirmPasswordController,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: 'Konfirmasi password baru',
                border: OutlineInputBorder(),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: _isSaving ? null : () => Navigator.of(context).pop(),
            child: const Text('Batal'),
          ),
          FilledButton(
            onPressed: _isSaving
                ? null
                : () async {
                    final currentPassword = currentPasswordController.text
                        .trim();
                    final newPassword = newPasswordController.text.trim();
                    final confirmPassword = confirmPasswordController.text
                        .trim();

                    if (currentPassword.isEmpty ||
                        newPassword.length < 4 ||
                        confirmPassword.length < 4) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text(
                            'Password lama dan password baru minimal 4 karakter.',
                          ),
                        ),
                      );
                      return;
                    }

                    if (newPassword != confirmPassword) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text('Konfirmasi password baru tidak sama.'),
                        ),
                      );
                      return;
                    }

                    if (currentPassword == newPassword) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text(
                            'Password baru harus berbeda dari password lama.',
                          ),
                        ),
                      );
                      return;
                    }

                    setState(() => _isSaving = true);
                    try {
                      await _authService.changeOwnPassword(
                        currentPassword: currentPassword,
                        newPassword: newPassword,
                      );
                      if (!context.mounted) return;
                      Navigator.of(context).pop();
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text('Password berhasil diganti.'),
                        ),
                      );
                    } catch (e) {
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(content: Text('Gagal ganti password: $e')),
                      );
                    } finally {
                      if (mounted) {
                        setState(() => _isSaving = false);
                      }
                    }
                  },
            child: const Text('Simpan Password'),
          ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    _nameController.dispose();
    _usernameNikController.dispose();
    _identityNumberController.dispose();
    _workLocationController.dispose();
    _jabatanController.dispose();
    _statusPegawaiController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Setting Profile')),
      body: Form(
        key: _formKey,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            // Hero profile card
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(20),
                gradient: const LinearGradient(
                  colors: [Color(0xFF2563EB), Color(0xFF1D4ED8), Color(0xFF7C3AED)],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                boxShadow: [
                  BoxShadow(
                    color: const Color(0xFF2563EB).withValues(alpha: 0.30),
                    blurRadius: 20,
                    offset: const Offset(0, 8),
                  ),
                ],
              ),
              child: Row(
                children: [
                  Container(
                    width: 56,
                    height: 56,
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.20),
                      borderRadius: BorderRadius.circular(18),
                    ),
                    child: const Icon(Icons.person_outline_rounded, color: Colors.white, size: 28),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _nameController.text.isNotEmpty ? _nameController.text : 'Pegawai',
                          style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w800,
                            fontSize: 18,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          _usernameNikController.text.isNotEmpty ? _usernameNikController.text : '-',
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.75),
                            fontSize: 13,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            // Section: Data Pribadi
            _buildSectionLabel('Data Pribadi'),
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
              ),
              child: Column(
                children: [
                  TextFormField(
                    controller: _nameController,
                    readOnly: true,
                    enabled: false,
                    decoration: const InputDecoration(
                      labelText: 'Nama *',
                      prefixIcon: Icon(Icons.badge_outlined, color: Color(0xFF9CA3AF)),
                    ),
                    validator: (value) {
                      if (value == null || value.trim().isEmpty) return 'Nama wajib diisi';
                      return null;
                    },
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: _employeeType,
                    decoration: const InputDecoration(
                      labelText: 'Tipe Pegawai *',
                      prefixIcon: Icon(Icons.work_outline_rounded, color: Color(0xFF9CA3AF)),
                    ),
                    items: ProfileService.employeeTypeOptions
                        .map((e) => DropdownMenuItem<String>(
                              value: e,
                              child: Text(e == 'NON_ASN' ? 'NON ASN' : e),
                            ))
                        .toList(),
                    onChanged: (value) {
                      if (value == null) return;
                      setState(() => _employeeType = value);
                    },
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    key: const Key('profile_username_nik_field'),
                    controller: _usernameNikController,
                    enabled: false,
                    decoration: const InputDecoration(
                      labelText: 'Username/NIK *',
                      prefixIcon: Icon(Icons.fingerprint, color: Color(0xFF9CA3AF)),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            // Section: Informasi Jabatan
            _buildSectionLabel('Informasi Jabatan'),
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
              ),
              child: Column(
                children: [
                  TextFormField(
                    key: const Key('profile_jabatan_field'),
                    controller: _jabatanController,
                    enabled: false,
                    decoration: const InputDecoration(
                      labelText: 'Jabatan',
                      prefixIcon: Icon(Icons.business_center_outlined, color: Color(0xFF9CA3AF)),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    key: const Key('profile_status_pegawai_field'),
                    controller: _statusPegawaiController,
                    enabled: false,
                    decoration: const InputDecoration(
                      labelText: 'Status Pegawai',
                      prefixIcon: Icon(Icons.verified_outlined, color: Color(0xFF9CA3AF)),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            // Section: Lokasi Kerja
            _buildSectionLabel('Lokasi Kerja'),
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
              ),
              child: Column(
                children: [
                  TextFormField(
                    controller: _workLocationController,
                    readOnly: true,
                    enabled: false,
                    decoration: const InputDecoration(
                      labelText: 'Lokasi Kerja *',
                      hintText: 'Contoh: UPB / Kegiatan yang diawasi',
                      prefixIcon: Icon(Icons.location_on_outlined, color: Color(0xFF9CA3AF)),
                    ),
                    validator: (value) {
                      if (value == null || value.trim().isEmpty) return 'Lokasi kerja wajib diisi';
                      return null;
                    },
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: _snvt.isEmpty ? null : _snvt,
                    decoration: const InputDecoration(
                      labelText: 'SNVT *',
                      prefixIcon: Icon(Icons.account_balance_outlined, color: Color(0xFF9CA3AF)),
                    ),
                    items: ProfileService.snvtOptions
                        .map((e) => DropdownMenuItem<String>(value: e, child: Text(e)))
                        .toList(),
                    onChanged: (value) {
                      if (value == null) return;
                      setState(() => _snvt = value);
                    },
                    validator: (value) {
                      if (value == null || value.isEmpty) return 'SNVT wajib dipilih';
                      return null;
                    },
                  ),
                ],
              ),
            ),
            const SizedBox(height: 24),
            // Actions
            SizedBox(
              width: double.infinity,
              height: 50,
              child: OutlinedButton.icon(
                onPressed: _isSaving ? null : _showChangePasswordDialog,
                icon: const Icon(Icons.password_outlined),
                label: const Text('Ganti Password'),
                style: OutlinedButton.styleFrom(
                  side: const BorderSide(color: Color(0xFFE5E7EB)),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                ),
              ),
            ),
            const SizedBox(height: 12),
            SizedBox(
              width: double.infinity,
              height: 52,
              child: Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(14),
                  gradient: const LinearGradient(
                    colors: [Color(0xFF2563EB), Color(0xFF1D4ED8)],
                  ),
                  boxShadow: [
                    BoxShadow(
                      color: const Color(0xFF2563EB).withValues(alpha: 0.30),
                      blurRadius: 12,
                      offset: const Offset(0, 4),
                    ),
                  ],
                ),
                child: ElevatedButton.icon(
                  onPressed: _isSaving ? null : _save,
                  icon: const Icon(Icons.save_outlined, color: Colors.white),
                  label: Text(
                    _isSaving ? 'Menyimpan...' : 'Simpan Profile',
                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                  ),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.transparent,
                    shadowColor: Colors.transparent,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                  ),
                ),
              ),
            ),
            const SizedBox(height: 24),
          ],
        ),
      ),
    );
  }

  Widget _buildSectionLabel(String title) {
    return Padding(
      padding: const EdgeInsets.only(left: 4),
      child: Text(
        title,
        style: const TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.w700,
          color: Color(0xFF6B7280),
          letterSpacing: 0.5,
        ),
      ),
    );
  }
}

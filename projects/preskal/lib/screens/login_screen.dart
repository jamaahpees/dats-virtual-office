import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/auth_service.dart';
import '../utils/constants.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, AuthService? authService, dynamic supabaseClient})
    : _authService = authService,
      _supabaseClient = supabaseClient;

  final AuthService? _authService;
  final dynamic _supabaseClient;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _usernameController = TextEditingController();
  final _passwordController = TextEditingController();
  late final AuthService _authService;
  late final dynamic _supabaseClient;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _authService = widget._authService ?? AuthService();
    _supabaseClient = widget._supabaseClient ?? Supabase.instance.client;
  }

  Future<void> _handleLogin() async {
    if (_isSubmitting) return;

    final username = _usernameController.text.trim();
    final password = _passwordController.text.trim();

    if (username.isEmpty || password.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Masukkan Username dan Password')),
      );
      return;
    }

    setState(() => _isSubmitting = true);
    try {
      final isTesterLogin =
          username.toLowerCase() == kTesterUsername &&
          password == kTesterPassword;

      if (isTesterLogin) {
        await _authService.loginTesterBypass(
          username: username,
          password: password,
        );
        await _authService.clearOwnLocalHistory();
      } else {
        final user = await _authService.login(username, password);
        if (user == null) {
          if (!mounted) return;
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Username/password tidak valid.')),
          );
          return;
        }
        if (user.isAdmin) {
          await _authService.clearOwnLocalHistory();
        }
      }

      if (!mounted) return;
      Navigator.pushReplacementNamed(context, '/dashboard');
    } catch (e) {
      if (!mounted) return;
      final message = e is AuthServiceException ? e.message : 'Login gagal: $e';
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(message)));
    } finally {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF2563EB),
      body: Container(
        width: double.infinity,
        height: double.infinity,
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [Color(0xFF2563EB), Color(0xFF1D4ED8), Color(0xFF1E40AF)],
          ),
        ),
        child: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 24),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  // Logo
                  Container(
                    width: 90,
                    height: 90,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(24),
                      color: Colors.white,
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(alpha: 0.15),
                          blurRadius: 20,
                          offset: const Offset(0, 8),
                        ),
                      ],
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(24),
                      child: Image.asset(
                        'logo perbaikan.png',
                        width: 90,
                        height: 90,
                        fit: BoxFit.cover,
                      ),
                    ),
                  ),
                  const SizedBox(height: 20),
                  const Text(
                    'PresKal',
                    style: TextStyle(
                      fontSize: 30,
                      fontWeight: FontWeight.w800,
                      color: Colors.white,
                      letterSpacing: -0.5,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Sistem Presensi Digital',
                    style: TextStyle(
                      fontSize: 14,
                      color: Colors.white.withValues(alpha: 0.70),
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 32),
                  // Login Card
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(24),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(24),
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(alpha: 0.10),
                          blurRadius: 30,
                          offset: const Offset(0, 12),
                        ),
                      ],
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Masuk',
                          style: TextStyle(
                            fontSize: 22,
                            fontWeight: FontWeight.w800,
                            color: Color(0xFF111827),
                          ),
                        ),
                        const SizedBox(height: 4),
                        const Text(
                          'Silakan masuk dengan akun pegawai Anda',
                          style: TextStyle(
                            fontSize: 13,
                            color: Color(0xFF9CA3AF),
                          ),
                        ),
                        const SizedBox(height: 24),
                        TextField(
                          controller: _usernameController,
                          decoration: InputDecoration(
                            labelText: 'Username Pegawai',
                            prefixIcon: Icon(
                              Icons.person_outline_rounded,
                              color: const Color(0xFF9CA3AF),
                            ),
                            fillColor: const Color(0xFFF9FAFB),
                          ),
                        ),
                        const SizedBox(height: 14),
                        TextField(
                          controller: _passwordController,
                          obscureText: true,
                          decoration: InputDecoration(
                            labelText: 'Password',
                            prefixIcon: Icon(
                              Icons.lock_outline_rounded,
                              color: const Color(0xFF9CA3AF),
                            ),
                            fillColor: const Color(0xFFF9FAFB),
                          ),
                        ),
                        const SizedBox(height: 24),
                        // Login Button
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
                                  color: const Color(0xFF2563EB).withValues(alpha: 0.35),
                                  blurRadius: 12,
                                  offset: const Offset(0, 4),
                                ),
                              ],
                            ),
                            child: ElevatedButton(
                              onPressed: _isSubmitting ? null : _handleLogin,
                              style: ElevatedButton.styleFrom(
                                backgroundColor: Colors.transparent,
                                shadowColor: Colors.transparent,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(14),
                                ),
                              ),
                              child: _isSubmitting
                                  ? const SizedBox(
                                      width: 22,
                                      height: 22,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2.5,
                                        color: Colors.white,
                                      ),
                                    )
                                  : const Text(
                                      'MASUK',
                                      style: TextStyle(
                                        fontSize: 15,
                                        fontWeight: FontWeight.w800,
                                        color: Colors.white,
                                        letterSpacing: 0.5,
                                      ),
                                    ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  // Lapor Admin Button
                  TextButton(
                    onPressed: _showLaporAdminOptions,
                    style: TextButton.styleFrom(
                      foregroundColor: Colors.white.withValues(alpha: 0.9),
                    ),
                    child: const Text(
                      'Lapor Admin',
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w600,
                        decoration: TextDecoration.underline,
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  void _showLaporAdminOptions() {
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Lapor Admin'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.chat, color: Color(0xFF25D366)),
              title: const Text('Lapor via WhatsApp'),
              subtitle: const Text('Kirim laporan melalui WhatsApp'),
              onTap: () {
                Navigator.pop(context);
                _laporViaWhatsApp();
              },
            ),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.report_problem, color: Color(0xFF2563EB)),
              title: const Text('Lapor via Sistem'),
              subtitle: const Text('Kirim laporan melalui formulir'),
              onTap: () {
                Navigator.pop(context);
                _showLaporFormDialog();
              },
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Batal'),
          ),
        ],
      ),
    );
  }

  Future<void> _laporViaWhatsApp() async {
    const phoneNumber = '6289613256502';
    const message = '''*LAPORAN KENDALA APLIKASI*
---------------------------------------
*Kategori:* Error / Permasalahan
*Uraian Kendala:* Izin menyampaikan, ada kendala pada ................................

_(Mohon tambahkan lampiran foto/screenshot jika perlu)_''';

    final Uri url = Uri.parse(
      'https://wa.me/$phoneNumber?text=${Uri.encodeComponent(message)}',
    );

    if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Gagal membuka WhatsApp')),
        );
      }
    }
  }

  void _showLaporFormDialog() {
    final formKey = GlobalKey<FormState>();
    final namaController = TextEditingController();
    final kontakController = TextEditingController();
    final uraianController = TextEditingController();
    String kategori = 'Error';

    showDialog(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setState) => AlertDialog(
          title: const Text('Lapor via Sistem'),
          content: SingleChildScrollView(
            child: Form(
              key: formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextFormField(
                    controller: namaController,
                    decoration: const InputDecoration(
                      labelText: 'Nama Pengirim (opsional)',
                      prefixIcon: Icon(Icons.person_outline),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: kontakController,
                    decoration: const InputDecoration(
                      labelText: 'Kontak (opsional)',
                      prefixIcon: Icon(Icons.phone_outlined),
                    ),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: kategori,
                    decoration: const InputDecoration(
                      labelText: 'Kategori',
                      prefixIcon: Icon(Icons.category_outlined),
                    ),
                    items: const [
                      DropdownMenuItem(value: 'Error', child: Text('Error')),
                      DropdownMenuItem(value: 'Permasalahan', child: Text('Permasalahan')),
                      DropdownMenuItem(value: 'Saran', child: Text('Saran')),
                      DropdownMenuItem(value: 'Lainnya', child: Text('Lainnya')),
                    ],
                    onChanged: (value) {
                      if (value != null) {
                        setState(() {
                          kategori = value;
                        });
                      }
                    },
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: uraianController,
                    decoration: const InputDecoration(
                      labelText: 'Uraian Kendala',
                      prefixIcon: Icon(Icons.description_outlined),
                      hintText: 'Jelaskan kendala yang dialami (min 10 karakter)',
                    ),
                    maxLines: 4,
                    maxLength: 2000,
                    validator: (value) {
                      if (value == null || value.trim().isEmpty) {
                        return 'Uraian wajib diisi';
                      }
                      if (value.trim().length < 10) {
                        return 'Uraian minimal 10 karakter';
                      }
                      return null;
                    },
                  ),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Batal'),
            ),
            ElevatedButton(
              onPressed: () async {
                if (formKey.currentState!.validate()) {
                  Navigator.pop(context);
                  await _submitLaporan(
                    nama: namaController.text.trim(),
                    kontak: kontakController.text.trim(),
                    kategori: kategori,
                    uraian: uraianController.text.trim(),
                  );
                }
              },
              child: const Text('Kirim'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _submitLaporan({
    required String nama,
    required String kontak,
    required String kategori,
    required String uraian,
  }) async {
    try {
      final response = await _supabaseClient.rpc(
        'pn_insert_laporan',
        params: {
          'p_wa_number': null,
          'p_contact_info': kontak.isEmpty ? '' : kontak,
          'p_sender_name': nama.isEmpty ? '' : nama,
          'p_kategori': kategori,
          'p_uraian': uraian,
          'p_media_url': '',
          'p_client_ip': null,
        },
      );

      if (!mounted) return;

      final laporanId = response['laporan_id'] ?? 'LK-XXX';
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Laporan terkirim dengan ID: $laporanId'),
          backgroundColor: Colors.green,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Gagal mengirim laporan: ${e.toString()}'),
          backgroundColor: Colors.red,
        ),
      );
    }
  }

  @override
  void dispose() {
    _usernameController.dispose();
    _passwordController.dispose();
    super.dispose();
  }
}

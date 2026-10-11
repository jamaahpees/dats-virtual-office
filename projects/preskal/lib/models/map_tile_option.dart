class MapTileOption {
  const MapTileOption({
    required this.label,
    required this.urlTemplate,
    this.userAgentPackageName,
  });

  final String label;
  final String urlTemplate;
  final String? userAgentPackageName;
}

/// Version comparison utilities for app version gating
/// 
/// Supports version format: "major.minor.patch+build" (e.g., "1.1.2+17")
library;

/// Compare two version strings in format "major.minor.patch+build"
/// Returns true if installed < minimum (needs update)
bool isVersionBelow(String installed, String minimum) {
  final installedParts = parseVersion(installed);
  final minimumParts = parseVersion(minimum);

  // Compare major.minor.patch
  for (int i = 0; i < 3; i++) {
    if (installedParts[i] < minimumParts[i]) return true;
    if (installedParts[i] > minimumParts[i]) return false;
  }

  // If major.minor.patch are equal, compare build number
  return installedParts[3] < minimumParts[3];
}

/// Parse version string "1.1.2+17" into [major, minor, patch, build]
List<int> parseVersion(String version) {
  final parts = version.split('+');
  final versionParts = parts[0].split('.');
  final buildNumber = parts.length > 1 ? int.tryParse(parts[1]) ?? 0 : 0;

  return [
    int.tryParse(versionParts[0]) ?? 0,
    int.tryParse(versionParts[1]) ?? 0,
    int.tryParse(versionParts[2]) ?? 0,
    buildNumber,
  ];
}

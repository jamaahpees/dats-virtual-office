import 'package:flutter_test/flutter_test.dart';
import 'package:aplikasiabsensi/utils/version_utils.dart';

void main() {
  group('Version Comparison Tests', () {
    test('parseVersion should correctly parse version string', () {
      expect(parseVersion('1.1.2+17'), [1, 1, 2, 17]);
      expect(parseVersion('2.0.0+1'), [2, 0, 0, 1]);
      expect(parseVersion('0.9.5+99'), [0, 9, 5, 99]);
      expect(parseVersion('1.0.0'), [1, 0, 0, 0]); // No build number
    });

    test('isVersionBelow should return true when installed < minimum (major)', () {
      expect(isVersionBelow('1.0.0+1', '2.0.0+1'), true);
      expect(isVersionBelow('0.9.9+99', '1.0.0+1'), true);
    });

    test('isVersionBelow should return true when installed < minimum (minor)', () {
      expect(isVersionBelow('1.0.0+1', '1.1.0+1'), true);
      expect(isVersionBelow('1.0.9+99', '1.1.0+1'), true);
    });

    test('isVersionBelow should return true when installed < minimum (patch)', () {
      expect(isVersionBelow('1.1.0+1', '1.1.1+1'), true);
      expect(isVersionBelow('1.1.1+1', '1.1.2+1'), true);
    });

    test('isVersionBelow should return true when installed < minimum (build)', () {
      expect(isVersionBelow('1.1.2+16', '1.1.2+17'), true);
      expect(isVersionBelow('1.1.2+1', '1.1.2+100'), true);
    });

    test('isVersionBelow should return false when installed >= minimum', () {
      expect(isVersionBelow('1.1.2+17', '1.1.2+17'), false); // Equal
      expect(isVersionBelow('1.1.2+18', '1.1.2+17'), false); // Newer build
      expect(isVersionBelow('1.1.3+1', '1.1.2+99'), false); // Newer patch
      expect(isVersionBelow('1.2.0+1', '1.1.9+99'), false); // Newer minor
      expect(isVersionBelow('2.0.0+1', '1.9.9+99'), false); // Newer major
    });

    test('isVersionBelow should handle current app version (1.1.2+17)', () {
      // Current version in pubspec.yaml is 1.1.2+17
      expect(isVersionBelow('1.1.2+17', '1.1.0+16'), false); // Should allow (current > min)
      expect(isVersionBelow('1.1.2+17', '1.1.2+17'), false); // Should allow (current == min)
      expect(isVersionBelow('1.1.2+17', '1.1.2+18'), true);  // Should block (current < min)
      expect(isVersionBelow('1.1.2+17', '2.0.0+1'), true);   // Should block (major update)
    });

    test('isVersionBelow edge cases', () {
      expect(isVersionBelow('0.0.0+0', '0.0.0+1'), true);
      expect(isVersionBelow('0.0.0+1', '0.0.0+1'), false);
      expect(isVersionBelow('99.99.99+999', '1.0.0+1'), false);
    });
  });

  group('Version Gate Logic Tests', () {
    test('Version gate scenarios - documented behavior', () {
      // Scenario 1: Old version should be blocked
      const installedOld = '1.0.0+10';
      const minRequired = '1.1.2+17';
      expect(isVersionBelow(installedOld, minRequired), true,
          reason: 'Old version should trigger update screen');

      // Scenario 2: Current version should pass
      const installedCurrent = '1.1.2+17';
      expect(isVersionBelow(installedCurrent, minRequired), false,
          reason: 'Current version should allow app to start');

      // Scenario 3: Newer version should pass
      const installedNew = '1.2.0+20';
      expect(isVersionBelow(installedNew, minRequired), false,
          reason: 'Newer version should allow app to start');

      // Scenario 4: Default minimum version behavior
      const defaultMin = '1.1.0+16';
      expect(isVersionBelow('1.0.9+15', defaultMin), true,
          reason: 'Version below default minimum should be blocked');
      expect(isVersionBelow('1.1.0+16', defaultMin), false,
          reason: 'Version equal to default minimum should pass');
    });
  });
}

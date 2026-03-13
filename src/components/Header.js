import React from 'react';
import {View, Text, TouchableOpacity, StyleSheet} from 'react-native';
import colors from '../theme/colors';

const Header = ({onMenuPress, onSyncPress}) => (
  <View style={styles.container}>
    <TouchableOpacity
      style={styles.menuBtn}
      onPress={onMenuPress}
      activeOpacity={0.7}
      hitSlop={{top: 8, bottom: 8, left: 8, right: 8}}>
      <View style={styles.bar} />
      <View style={styles.bar} />
      <View style={styles.bar} />
    </TouchableOpacity>

    <Text style={styles.title}>Local AI</Text>

    <TouchableOpacity
      style={styles.syncBtn}
      onPress={onSyncPress}
      activeOpacity={0.7}
      hitSlop={{top: 8, bottom: 8, left: 8, right: 8}}>
      <Text style={styles.syncText}>⟳</Text>
    </TouchableOpacity>
    <View style={styles.divider} />
  </View>
);

const styles = StyleSheet.create({
  container: {
    backgroundColor: colors.background,
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 14,
    paddingHorizontal: 16,
  },
  menuBtn: {
    width: 28,
    height: 28,
    justifyContent: 'center',
  },
  bar: {
    width: 20,
    height: 2,
    backgroundColor: colors.text,
    borderRadius: 1,
    marginVertical: 2,
  },
  title: {
    flex: 1,
    color: colors.text,
    fontSize: 18,
    fontWeight: '700',
    textAlign: 'center',
  },
  spacer: {
    width: 28,
  },
  syncBtn: {
    width: 28,
    height: 28,
    alignItems: 'center',
    justifyContent: 'center',
  },
  syncText: {
    color: colors.text,
    fontSize: 20,
    fontWeight: '700',
  },
  divider: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    height: 1,
    backgroundColor: colors.divider,
  },
});

export default Header;

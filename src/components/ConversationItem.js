import React from 'react';
import {View, Text, TouchableOpacity, StyleSheet} from 'react-native';
import colors from '../theme/colors';

const ConversationItem = ({title, preview, timestamp, onPress}) => (
  <TouchableOpacity style={styles.container} onPress={onPress} activeOpacity={0.7}>
    <View style={styles.content}>
      <Text style={styles.title} numberOfLines={1}>
        {title}
      </Text>
      <Text style={styles.preview} numberOfLines={1}>
        {preview}
      </Text>
    </View>
    {timestamp ? <Text style={styles.timestamp}>{timestamp}</Text> : null}
  </TouchableOpacity>
);

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.divider,
  },
  content: {
    flex: 1,
    marginRight: 8,
  },
  title: {
    color: colors.text,
    fontSize: 15,
    fontWeight: '600',
    marginBottom: 3,
  },
  preview: {
    color: colors.placeholder,
    fontSize: 13,
    lineHeight: 18,
  },
  timestamp: {
    color: colors.placeholder,
    fontSize: 12,
  },
});

export default ConversationItem;

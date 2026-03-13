import React, {useEffect, useRef, useState} from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  TouchableWithoutFeedback,
  Animated,
  Dimensions,
  StyleSheet,
} from 'react-native';
import ConversationItem from './ConversationItem';
import colors from '../theme/colors';
import {fetchConversations} from '../services/api';

const {width: SCREEN_WIDTH} = Dimensions.get('window');
const SIDEBAR_WIDTH = SCREEN_WIDTH * 0.75;

const Sidebar = ({visible, onClose, onNewChat, onSelectConversation}) => {
  const translateX = useRef(new Animated.Value(-SIDEBAR_WIDTH)).current;
  const overlayOpacity = useRef(new Animated.Value(0)).current;
  const [conversations, setConversations] = useState([]);

  useEffect(() => {
    if (visible) {
      fetchConversations()
        .then(data => setConversations(data))
        .catch(() => {});
      Animated.parallel([
        Animated.timing(translateX, {
          toValue: 0,
          duration: 250,
          useNativeDriver: true,
        }),
        Animated.timing(overlayOpacity, {
          toValue: 1,
          duration: 250,
          useNativeDriver: true,
        }),
      ]).start();
    } else {
      Animated.parallel([
        Animated.timing(translateX, {
          toValue: -SIDEBAR_WIDTH,
          duration: 200,
          useNativeDriver: true,
        }),
        Animated.timing(overlayOpacity, {
          toValue: 0,
          duration: 200,
          useNativeDriver: true,
        }),
      ]).start();
    }
  }, [visible, translateX, overlayOpacity]);

  const renderItem = ({item}) => (
    <ConversationItem
      title={item.title}
      preview={item.summary || ''}
      onPress={() => onSelectConversation?.(item.id)}
    />
  );

  return (
    <View style={styles.root} pointerEvents={visible ? 'auto' : 'none'}>
      <Animated.View
        style={[styles.overlay, {opacity: overlayOpacity}]}>
        <TouchableWithoutFeedback onPress={onClose}>
          <View style={StyleSheet.absoluteFill} />
        </TouchableWithoutFeedback>
      </Animated.View>

      <Animated.View
        style={[styles.sidebar, {transform: [{translateX}]}]}>
        <TouchableOpacity
          style={styles.newChatBtn}
          onPress={onNewChat}
          activeOpacity={0.7}>
          <Text style={styles.newChatIcon}>+</Text>
          <Text style={styles.newChatText}>New Chat</Text>
        </TouchableOpacity>

        <FlatList
          data={conversations}
          renderItem={renderItem}
          keyExtractor={item => item.id}
          style={styles.list}
        />
      </Animated.View>
    </View>
  );
};

const styles = StyleSheet.create({
  root: {
    ...StyleSheet.absoluteFillObject,
    zIndex: 10,
  },
  overlay: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: colors.overlay,
  },
  sidebar: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    left: 0,
    width: SIDEBAR_WIDTH,
    backgroundColor: colors.sidebarBackground,
    paddingTop: 50,
  },
  newChatBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: colors.divider,
    marginBottom: 4,
  },
  newChatIcon: {
    color: colors.userBubble,
    fontSize: 22,
    fontWeight: '700',
    marginRight: 10,
  },
  newChatText: {
    color: colors.text,
    fontSize: 16,
    fontWeight: '600',
  },
  list: {
    flex: 1,
  },
});

export default Sidebar;

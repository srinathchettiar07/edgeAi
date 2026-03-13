import React, {useRef, useEffect} from 'react';
import {FlatList, StyleSheet} from 'react-native';
import MessageBubble from './MessageBubble';
import colors from '../theme/colors';

const MessageList = ({messages}) => {
  const flatListRef = useRef(null);

  useEffect(() => {
    if (messages.length > 0 && flatListRef.current) {
      setTimeout(() => {
        flatListRef.current?.scrollToEnd({animated: true});
      }, 100);
    }
  }, [messages]);

  const renderItem = ({item}) => (
    <MessageBubble role={item.role} text={item.text} />
  );

  return (
    <FlatList
      ref={flatListRef}
      data={messages}
      renderItem={renderItem}
      keyExtractor={item => item.id}
      style={styles.list}
      contentContainerStyle={styles.content}
      onContentSizeChange={() =>
        flatListRef.current?.scrollToEnd({animated: true})
      }
    />
  );
};

const styles = StyleSheet.create({
  list: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    paddingVertical: 12,
  },
});

export default MessageList;

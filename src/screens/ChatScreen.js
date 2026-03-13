import React, {useState, useCallback, useRef} from 'react';
import {View, StyleSheet, KeyboardAvoidingView, Platform, Alert} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';
import Header from '../components/Header';
import MessageList from '../components/MessageList';
import ChatInput from '../components/ChatInput';
import Sidebar from '../components/Sidebar';
import colors from '../theme/colors';
import {sendMessageStreaming, fetchMessages, triggerSync} from '../services/api';

let nextLocalId = 1;

const ChatScreen = () => {
  const [messages, setMessages] = useState([]);
  const [sidebarVisible, setSidebarVisible] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  // useRef so XHR callbacks always read the latest value instantly,
  // with no stale-closure risk and no extra re-renders
  const conversationIdRef = useRef(null);
  const assistantIdRef = useRef(null);

  const handleSend = useCallback(
    async text => {
      if (isLoading) return;

      // Add user bubble immediately
      const userMsg = {id: String(nextLocalId++), role: 'user', text};
      // Add placeholder assistant bubble for streaming
      const asstId = String(nextLocalId++);
      assistantIdRef.current = asstId;
      const assistantMsg = {id: asstId, role: 'assistant', text: ''};

      setMessages(prev => [...prev, userMsg, assistantMsg]);
      setIsLoading(true);

      try {
        await sendMessageStreaming(text, conversationIdRef.current, {
          onToken: (token, convId) => {
            if (convId && !conversationIdRef.current) {
              conversationIdRef.current = convId;
            }
            setMessages(prev =>
              prev.map(m =>
                m.id === assistantIdRef.current
                  ? {...m, text: m.text + token}
                  : m,
              ),
            );
          },
          onDone: (_fullText, convId) => {
            if (convId) conversationIdRef.current = convId;
          },
        });
      } catch (err) {
        // Show error in the assistant bubble
        setMessages(prev =>
          prev.map(m =>
            m.id === assistantIdRef.current
              ? {...m, text: `⚠ ${err.message}`}
              : m,
          ),
        );
      } finally {
        setIsLoading(false);
      }
    },
    [isLoading],
  );

  const openSidebar = useCallback(() => setSidebarVisible(true), []);
  const closeSidebar = useCallback(() => setSidebarVisible(false), []);

  const handleNewChat = useCallback(() => {
    setMessages([]);
    conversationIdRef.current = null;
    setSidebarVisible(false);
  }, []);

  const handleSelectConversation = useCallback(async id => {
    setSidebarVisible(false);
    setIsLoading(true);
    try {
      const msgs = await fetchMessages(id);
      const formatted = msgs.map(m => ({
        id: String(m.id),
        role: m.role,
        text: m.content,
      }));
      setMessages(formatted);
      conversationIdRef.current = id;
    } catch {
      Alert.alert('Error', 'Could not load conversation');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const handleSync = useCallback(async () => {
    try {
      const result = await triggerSync();
      if (result.success) {
        Alert.alert('Sync Complete', `${result.messages_synced} messages synced`);
      } else {
        Alert.alert('Sync', result.errors?.[0] || 'Sync finished with issues');
      }
    } catch {
      Alert.alert('Sync Failed', 'Could not reach sync server');
    }
  }, []);

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <View style={styles.flex}>
        <KeyboardAvoidingView
          style={styles.flex}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
          keyboardVerticalOffset={0}>
          <Header onMenuPress={openSidebar} onSyncPress={handleSync} />
          <MessageList messages={messages} />
          <ChatInput onSend={handleSend} disabled={isLoading} />
        </KeyboardAvoidingView>

        <Sidebar
          visible={sidebarVisible}
          onClose={closeSidebar}
          onNewChat={handleNewChat}
          onSelectConversation={handleSelectConversation}
        />
      </View>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: colors.background,
  },
  flex: {
    flex: 1,
  },
});

export default ChatScreen;

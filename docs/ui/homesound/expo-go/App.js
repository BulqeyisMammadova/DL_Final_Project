import React, { useEffect, useRef } from 'react';
import { StatusBar, StyleSheet, View } from 'react-native';
import { WebView } from 'react-native-webview';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Notifications from 'expo-notifications';
import { makeBridge } from './bridge';
import html from './ui';
import { File, Paths } from 'expo-file-system';
import images from './images';

async function getImage(key) {
  const data = images[key];
  if (typeof data !== 'string') return null;
  const out = new File(Paths.cache, 'homesound-flow-3d-' + key + '.png');
  await out.write(data, { encoding: 'base64' });
  return out.uri;
}

// The supplied HTML contains the UI, fonts and artwork. Restrict the inline page to these resources.
const csp = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'">`;
const source = { html: html.replace('<head>', '<head>' + csp), baseUrl: 'about:blank' };
const callbacks = new Set(['flowOpenEvent', 'flowRestore', 'flowNativeNote', 'flowScheduled']);

Notifications.setNotificationHandler({
  handleNotification: async ({ request }) => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: request.content.data?.sound !== false,
    shouldSetBadge: false,
  }),
});

export default function App() {
  const view = useRef(null);
  const bridge = useRef(null);
  if (!bridge.current) {
    bridge.current = makeBridge(Notifications, AsyncStorage, (fn, value) => {
      if (!callbacks.has(fn)) return;
      const argument = JSON.stringify(value)
        .replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
      view.current?.injectJavaScript(
        "if(typeof window." + fn + "==='function')window." + fn + "(" + argument + ");true;"
      );
    }, getImage);
  }
  useEffect(() => {
    const b = bridge.current;
    const sub = Notifications.addNotificationResponseReceivedListener(b.tap);
    try { b.tap(Notifications.getLastNotificationResponse()); } catch {}
    return () => sub.remove();
  }, []);

  return (
    <View style={styles.page}>
      <StatusBar barStyle="dark-content" />
      <WebView
        ref={view}
        style={styles.page}
        source={source}
        originWhitelist={['*']}
        onShouldStartLoadWithRequest={({ url }) => url === 'about:blank'}
        onMessage={event => bridge.current.receive(event.nativeEvent.data)}
        onLoadStart={() => bridge.current.reset()}
        onContentProcessDidTerminate={() => view.current?.reload()}
        automaticallyAdjustContentInsets={false}
        contentInsetAdjustmentBehavior="never"
        keyboardDisplayRequiresUserAction={false}
        allowsLinkPreview={false}
        javaScriptCanOpenWindowsAutomatically={false}
        dataDetectorTypes="none"
        bounces={false}
        scrollEnabled={false}
      />
    </View>
  );
}
const styles = StyleSheet.create({ page: { flex: 1, backgroundColor: '#eff3f8' } });

import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { App as AntdApp, ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import dayjs from 'dayjs';
import 'dayjs/locale/zh-cn';
import 'antd/dist/reset.css';
import './styles.css';
import './design.css';
import './design-overrides.css';
import App from './App';

dayjs.locale('zh-cn');

async function start() {
  const bootstrap = (window as unknown as { YF_BOOTSTRAP?: () => Promise<boolean> }).YF_BOOTSTRAP;
  if (bootstrap) {
    try {
      await bootstrap();
    } catch (error) {
      console.warn('YF bootstrap failed', error);
    }
  }

  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <ConfigProvider
        locale={zhCN}
        theme={{
          token: {
            colorPrimary: '#17352c',
            colorInfo: '#2f6690',
            colorSuccess: '#1f7a5c',
            colorWarning: '#b7791f',
            colorError: '#b23b3b',
            colorText: '#1b2521',
            colorTextSecondary: '#5c6862',
            colorBorder: '#e2ddd2',
            colorBgLayout: '#f3f0e8',
            colorBgContainer: '#ffffff',
            borderRadius: 8,
            fontFamily: "'Microsoft YaHei UI', 'PingFang SC', 'Noto Sans SC', sans-serif",
            fontSize: 13,
          },
          components: {
            Table: {
              headerBg: '#fbfaf5',
              headerColor: '#8a948e',
              rowHoverBg: '#fbf8f1',
              borderColor: '#eeeae0',
            },
            Card: { headerBg: 'transparent' },
          },
        }}
      >
        <AntdApp>
          <BrowserRouter>
            <App />
          </BrowserRouter>
        </AntdApp>
      </ConfigProvider>
    </React.StrictMode>,
  );
}

void start();

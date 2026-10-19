# frontend — Vue 3 + TypeScript + Vite 控制台

当前为 **Mock 展示版**:从后端 `/api/v1/status`、`/api/v1/events` 拉取数据,
页面有显眼的 `MOCK DATA` 标识;不含用户认证,不实现任何安全规则
(安全判断以服务端为准)。

```bash
npm install
npm run dev      # 开发服务器,代理 /api 到 127.0.0.1:8000
npm run build    # 类型检查 + 生产构建(必须通过)
```

后端未启动时页面会显示加载失败与重试按钮。

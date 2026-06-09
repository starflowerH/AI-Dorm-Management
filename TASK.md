# 寝室自治系统 - 剩余修复任务

## 项目位置
- 前端: `/home/xiaoyuyu/work/dormitory-autonomy/web/`
- 后端: `/home/xiaoyuyu/work/dormitory-autonomy/app/`
- 部署路径: `/opt/1panel/apps/openresty/openresty/www/api.xyyxt.xyz/`
- 后端运行: systemd service `dorm-backend` (port 8002)
- 数据库: `dormitory_autonomy_db`, user: `app_user`, password: `app_password_2026`

## 任务清单

### 1. 偏好模块 - 保存后刷新不生效
用户保存偏好后刷新页面，数据没有回显，全部回到默认值。
- 检查后端 `GET /api/v1/preferences/my` 是否正确返回数据
- 检查前端 `PreferencesPage.tsx` 的 `fetchPreference` 是否正确将返回数据merge到state
- 可能问题：后端返回null或空对象，前端没有正确处理
- 重点检查：UserHabit模型的字段是否和前端PreferenceData完全匹配

### 2. 洞察模块 - 实际行动让用户填写
洞察页面中的"实际行动"应该是让用户手动填写/记录的，而不是只读展示。
- 检查 `InsightsPage.tsx` 中实际行动部分
- 让用户可以输入/编辑自己的实际行动记录
- 提交后保存到后端

### 3. 协商模块 - 最优解空白
点击最优解标签页显示空白。
- 检查后端 `POST /api/v1/negotiation/optimal-solution` 接口
- 检查前端 `NegotiationPage.tsx` 中最优解的渲染逻辑
- 确保5种解（纳什、KS、平等、功利、折中）正确返回并显示

### 4. 协商模块 - 提交方案只有ID
提交方案标签页只有方案ID和同意用户，看不到方案内容。
- 需要添加方案内容的文本框（textarea）让用户输入方案详情
- 或者支持文件上传
- 保存到后端时要存储方案内容文本

### 5. 治理模块 - 违规类型多样化
当前违规类型太少，需要增加：
- 未经同意拿别人东西
- 深夜打游戏影响他人
- 不打扫公共卫生
- 私自使用他人电器
- 其他常见寝室违规场景
- 在前端报告违规时提供多选

### 6. 治理模块 - 公约修订没有内容
发起公约修订只有ID，没有具体文件内容。
- 添加文本框让用户输入公约修订内容
- 或者支持文件上传
- 公约历史也要能显示完整内容

### 7. 治理模块 - 投票和公约历史空白
投票列表和公约历史点击后显示空白。
- 检查相关API端点是否返回数据
- 前端渲染逻辑是否正确

### 8. 管理员账号
在数据库中创建一个管理员账号（如果不存在），并告诉我账号密码。

## 技术要求
- 所有修改完成后必须 `npm run build` 构建前端
- 将 `dist/` 内容复制到 `/opt/1panel/apps/openresty/openresty/www/api.xyyxt.xyz/`
- 重启后端: `sudo systemctl restart dorm-backend`
- 验证后端健康: `curl http://127.0.0.1:8002/docs`

# LoginForm Backend

由 BackendCoder 根据契约生成：Express + Sequelize ORM。
目标数据库：**MySQL 8（生产部署）**；生产通过环境变量 `DATABASE_URL` 连接。
沙盒未配置 `DATABASE_URL` 时自动回退到 Node 22 内置 SQLite，
保证预览与 E2E 不依赖外部数据库。

- 表：`users`
- 集合路由：`/api/v1/users`
- 详情路由：`/api/v1/users/:user_id`
- 通用数据别名：`/api/data`
- 健康检查：`/api/health`（真实探测数据库；异常返回 503）
- 本地预览库：`data/fullstack.sqlite`
- 生产迁移：`node server/migrate.mjs`（执行 server/migrations/*.sql，
  需要 DATABASE_URL；应用启动不会调用 sync() 自动建表）

## 契约路由

- `POST /api/v1/users/login` — 用户登录，校验凭证返回 JWT
- `POST /api/v1/users/logout` — 用户登出，客户端清除 token
- `GET /api/v1/users` — 获取用户列表（admin 权限）
- `POST /api/v1/users` — 创建用户（admin 权限）
- `GET /api/v1/users/{user_id}` — 获取用户详情
- `PUT /api/v1/users/{user_id}` — 更新用户信息（admin 权限）
- `DELETE /api/v1/users/{user_id}` — 删除用户（admin 权限，软删除）
- `PATCH /api/v1/users/{user_id}/password` — 重置用户密码（admin 或本人）
- `GET /api/v1/facility-points` — 获取设施点位列表
- `POST /api/v1/facility-points` — 创建设施点位（admin 权限）
- `GET /api/v1/facility-points/{point_id}` — 获取设施点位详情
- `PUT /api/v1/facility-points/{point_id}` — 更新设施点位（admin 权限）
- `DELETE /api/v1/facility-points/{point_id}` — 删除设施点位（admin 权限，软删除）
- `GET /api/v1/inspection-tasks` — 获取巡检任务列表（按角色过滤）
- `POST /api/v1/inspection-tasks` — 创建巡检任务（admin 权限）
- `GET /api/v1/inspection-tasks/{task_id}` — 获取巡检任务详情
- `PUT /api/v1/inspection-tasks/{task_id}` — 更新巡检任务状态（负责人或 admin）
- `DELETE /api/v1/inspection-tasks/{task_id}` — 删除巡检任务（admin 权限，软删除）
- `GET /api/v1/inspection-tasks/{task_id}/image-records` — 获取某任务下的影像记录列表
- `POST /api/v1/inspection-tasks/{task_id}/image-records` — 上传影像记录到指定任务（负责人或 admin）
- `GET /api/v1/image-records` — 获取全部影像记录（admin/viewer）
- `POST /api/v1/image-records` — 创建影像记录（admin 或任务负责人）
- `GET /api/v1/image-records/{record_id}` — 获取影像记录详情
- `DELETE /api/v1/image-records/{record_id}` — 删除影像记录（admin 权限）
- `GET /api/dashboard/summary` — 仪表盘聚合数据：点位数、本月新增工单数、工单完成率

## 运行

```bash
node server/index.js
```

## 生产环境变量

```bash
NODE_ENV=production
DATABASE_URL='<mysql 连接串>'
DB_ENGINE=mysql
DB_SSL=true
PORT=3000
CORS_ORIGINS='https://your-frontend.example.com'
```

发布前必须执行迁移：

```bash
docker run --rm --env-file .env <image> node server/migrate.mjs
```

## 鉴权

- 首次登录默认 `admin / admin123`，可用 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 覆盖。
- 生产必须设置 `JWT_SECRET`；`viewer` 只读，`admin` / `inspector` 可写。
- 相关环境变量：`JWT_SECRET`、`ADMIN_USERNAME`、`ADMIN_PASSWORD`、`JWT_ACCESS_TTL`。

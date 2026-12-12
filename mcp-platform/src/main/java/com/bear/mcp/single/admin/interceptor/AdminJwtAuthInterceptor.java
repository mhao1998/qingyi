package com.bear.mcp.single.admin.interceptor;

import com.bear.mcp.single.admin.service.AdminJwtService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

/** 校验管理端 JWT，并把当前管理员身份放入 request attribute。 */
@Component
public class AdminJwtAuthInterceptor implements HandlerInterceptor {
    private final AdminJwtService jwtService;

    public AdminJwtAuthInterceptor(AdminJwtService jwtService) {
        this.jwtService = jwtService;
    }

    @Override
    public boolean preHandle(HttpServletRequest request,
                             HttpServletResponse response,
                             Object handler) throws java.io.IOException {
        String authorization = request.getHeader("Authorization");
        if (authorization == null || !authorization.startsWith("Bearer ")) {
            return writeUnauthorized(response, "未登录或Token缺失");
        }

        AdminJwtService.AdminJwtUser user;
        try {
            user = jwtService.verify(authorization.substring(7).trim());
        } catch (RuntimeException exception) {
            // 令牌过期或被篡改也应按 401 返回，而不是落到兜底的 500
            return writeUnauthorized(response, "Token 无效或已过期");
        }
        request.setAttribute("adminUserId", user.userId());
        request.setAttribute("adminUsername", user.username());
        return true;
    }

    /**
     * 拦截器里抛出的异常不会被 @RestControllerAdvice 捕获（那是 controller 层的事），
     * 所以这里直接写 401 响应体，保证管理台能识别为「未登录」而不是「系统错误」。
     */
    private boolean writeUnauthorized(HttpServletResponse response, String message)
            throws java.io.IOException {
        response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write(
                "{\"code\":401,\"message\":\"" + message + "\",\"data\":null}");
        return false;
    }
}

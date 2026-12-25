package com.bear.mcp.single.admin.controller;

import com.bear.mcp.single.common.api.ApiResponse;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;

@RestController
@RequestMapping("/api/admin/creator-agents")
public class CreatorAgentController {
 private final ObjectMapper mapper;
 private final String base;
 private final String token;
 public CreatorAgentController(ObjectMapper mapper,
   @Value("${YF_AGENT_BASE_URL:http://business-gateway:8080}") String base,
   @Value("${YF_INTERNAL_TOKEN:}") String token) {
  this.mapper=mapper; this.base=base; this.token=token;
 }
 @GetMapping("/profiles") public ApiResponse<JsonNode> profiles(){return ApiResponse.success(call("GET",null,"/profiles"));}
 @PutMapping("/profiles") public ApiResponse<JsonNode> update(@RequestBody JsonNode body){return ApiResponse.success(call("PUT",body,"/profiles"));}
 private JsonNode call(String method, JsonNode body) { return call(method,body,""); }
 private JsonNode call(String method, JsonNode body,String suffix) {
  if(token.isBlank()) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"达人配置服务尚未配置");
  try {
   var builder=HttpRequest.newBuilder(URI.create(base+"/api/mcp/creator-config"+suffix))
    .timeout(Duration.ofSeconds(10)).header("X-Internal-Token",token).header("Content-Type","application/json");
   if(method.equals("PUT")) builder.PUT(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body)));
   else builder.GET();
   var response=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build()
    .send(builder.build(),HttpResponse.BodyHandlers.ofString());
   if(response.statusCode()!=200) throw new ResponseStatusException(HttpStatus.valueOf(response.statusCode()),"配置读取或保存失败，请检查版本及字段格式");
   return mapper.readTree(response.body());
  } catch(ResponseStatusException e) {throw e;}
    catch(Exception e) {throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,"达人配置服务暂不可用");}
 }
 @GetMapping public ApiResponse<JsonNode> get(){return ApiResponse.success(call("GET",null));}
 @PutMapping public ApiResponse<JsonNode> save(@RequestBody JsonNode body){return ApiResponse.success(call("PUT",body));}
}

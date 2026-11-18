package ar.edu.utn.frc.devops.facturas;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import static org.junit.jupiter.api.Assertions.*;

// Comprueba servidor, JSON, fechas y persistencia despues de migrar a Boot 4.
// H2 es solo para esta prueba; el despliegue sigue usando MariaDB.
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
    "spring.datasource.url=jdbc:h2:mem:facturas;MODE=MySQL;DB_CLOSE_DELAY=-1",
    "spring.datasource.driver-class-name=org.h2.Driver",
    "spring.datasource.username=sa", "spring.datasource.password=",
    "spring.jpa.hibernate.ddl-auto=create-drop",
    "spring.jpa.properties.hibernate.dialect=org.hibernate.dialect.H2Dialect"
})
class FacturaHttpTest {
    @LocalServerPort
    int port;

    private final HttpClient client = HttpClient.newHttpClient();

    private HttpResponse<String> request(String method, String path, String body) throws Exception {
        return client.send(HttpRequest.newBuilder(URI.create("http://localhost:" + port + path))
            .timeout(Duration.ofSeconds(15))
            .header("Content-Type", "application/json")
            .method(method, HttpRequest.BodyPublishers.ofString(body)).build(),
            HttpResponse.BodyHandlers.ofString());
    }

    @Test
    void crudMantieneContratoHttpYFechas() throws Exception {
        String payload = """
            {"numero":"TEST-001","monto":123.45,"clienteId":1,"fechaEmision":"2026-11-18"}
            """;
        var created = request("POST", "/facturas", payload);
        assertEquals(201, created.statusCode(), created.body());
        var match = java.util.regex.Pattern.compile("\"id\"\\s*:\\s*(\\d+)").matcher(created.body());
        assertTrue(match.find(), created.body());
        String path = "/facturas/" + match.group(1);
        assertTrue(created.body().contains("2026-11-18"), created.body());
        var fetched = request("GET", path, "");
        assertEquals(200, fetched.statusCode(), fetched.body());
        assertTrue(fetched.body().contains("TEST-001"));
        var updated = request("PUT", path, payload.replace("TEST-001", "TEST-002"));
        assertEquals(200, updated.statusCode(), updated.body());
        assertTrue(updated.body().contains("TEST-002"));
        var listed = request("GET", "/facturas", "");
        assertEquals(200, listed.statusCode(), listed.body());
        assertTrue(listed.body().contains("TEST-002"));
        assertEquals(204, request("DELETE", path, "").statusCode());
        assertEquals(404, request("GET", path, "").statusCode());
    }
}

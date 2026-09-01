import java.io.BufferedReader;
import java.io.InputStreamReader;

public class SlowSum {
    public static void main(String[] args) throws Exception {
        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
        String line;
        while ((line = br.readLine()) != null) {
            Thread.sleep(2);
            String trimmed = line.trim();
            int sum = 0;
            if (!trimmed.isEmpty()) {
                for (String tok : trimmed.split("\\s+")) {
                    sum += Integer.parseInt(tok);
                }
            }
            System.out.println(sum);
        }
    }
}

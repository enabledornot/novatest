import java.io.BufferedReader;
import java.io.InputStreamReader;

public class CarolSum {
    public static void main(String[] args) throws Exception {
        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
        String line;
        while ((line = br.readLine()) != null) {
            String trimmed = line.trim();
            if (trimmed.isEmpty()) {
                // skip blank lines instead of printing 0
                continue;
            }
            int sum = 0;
            for (String tok : trimmed.split("\\s+")) {
                sum += Integer.parseInt(tok);
            }
            System.out.println(sum);
        }
    }
}

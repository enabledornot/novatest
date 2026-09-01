import java.io.BufferedReader;
import java.io.InputStreamReader;

public class Accumulator {
    public static void main(String[] args) throws Exception {
        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
        String line;
        int sum = 0; // bug: should be reset inside the loop, once per line
        while ((line = br.readLine()) != null) {
            String trimmed = line.trim();
            if (!trimmed.isEmpty()) {
                for (String tok : trimmed.split("\\s+")) {
                    sum += Integer.parseInt(tok);
                }
            }
            System.out.println(sum);
        }
    }
}

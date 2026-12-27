import com.google.gson.JsonPrimitive;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Runs against the pinned Gson library with the candidate class first on the classpath. */
public final class Numbers {
    private Numbers() {}

    private static boolean equivalent(Number a, Number b) {
        return new JsonPrimitive(a).equals(new JsonPrimitive(b));
    }

    private static void probe() {
        BigInteger low = new BigInteger("808933803388026932016705674");
        BigInteger high = new BigInteger("23648748948963264236478263434");
        BigInteger span = BigInteger.ONE.shiftLeft(64);
        System.out.println(Arrays.toString(new boolean[] {
            !equivalent(low, high),
            !equivalent(high, low),
            !equivalent(BigInteger.valueOf(-1), span.subtract(BigInteger.ONE)),
            equivalent(low, new BigInteger(low.toString())),
            equivalent(23L, BigInteger.valueOf(23)),
            equivalent(1.5, 1.5) && !equivalent(1.5, 2.5),
            equivalent(Double.NaN, Float.NaN)
        }));
    }

    private static void gate() {
        List<Number> values = new ArrayList<>();
        for (int power : new int[] {32, 53, 63, 64, 65, 127, 192}) {
            BigInteger x = BigInteger.ONE.shiftLeft(power);
            for (int offset : new int[] {-2, 0, 7}) {
                values.add(x.add(BigInteger.valueOf(offset)));
                values.add(x.negate().add(BigInteger.valueOf(offset)));
            }
        }
        values.addAll(Arrays.<Number>asList(
            -2, 0, 7L, (short) 7, Long.MAX_VALUE, Long.MIN_VALUE, 2.75, 2.75f,
            Double.NaN, Double.POSITIVE_INFINITY
        ));
        List<Integer> observations = new ArrayList<>();
        for (Number x : values) {
            for (Number y : values) {
                JsonPrimitive left = new JsonPrimitive(x);
                JsonPrimitive right = new JsonPrimitive(y);
                observations.add(!left.equals(right) ? 0 : left.hashCode() == right.hashCode() ? 1 : 2);
            }
        }
        System.out.println(observations);
    }

    public static void main(String[] args) {
        if ("probe".equals(args[0])) {
            probe();
        } else if ("gate".equals(args[0])) {
            gate();
        } else {
            throw new IllegalArgumentException();
        }
    }
}
